"""Locate torn logical SQLite exports and synthesize a least-cost repair."""

import argparse
import json
import math
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from itertools import combinations
from pathlib import Path

DEMO = {
    "tables": {
        name: {
            "columns": ["id", "active"],
            "initial": [[1, initial]],
            "copied": [[1, 1]],
            "cost": cost,
        }
        for name, initial, cost in [
            ("draft", 1, 2),
            ("review", 1, 3),
            ("live", 0, 9),
        ]
    },
    "transactions": [
        ["UPDATE draft SET active=0", "UPDATE live SET active=1"],
        ["UPDATE review SET active=0", "UPDATE draft SET active=1"],
    ],
}


def identifier(name):
    if not isinstance(name, str) or not re.fullmatch(
        "[A-Za-z_][A-Za-z_0-9]{0,62}", name
    ):
        raise ValueError(f"unsupported identifier {name!r}")
    return f'"{name}"'


def cell_key(cell):
    if (
        cell is None
        or isinstance(cell, str)
        or type(cell) is int
        and -(2**63) <= cell < 2**63
        or type(cell) is float
        and math.isfinite(cell)
    ):
        return repr(cell)
    raise ValueError("expected NULL, signed 64-bit integer, finite real or text")


def bag(rows):
    # Python representations preserve storage classes. Counter keeps duplicate rows.
    return Counter(tuple(map(cell_key, row)) for row in rows)


def load(db, tables, source):
    for name, spec in tables.items():
        columns = spec["columns"]
        if not isinstance(columns, list) or not 1 <= len(columns) <= 32:
            raise ValueError("expected 1..32 column names")
        table = identifier(name)
        db.execute(f"CREATE TABLE {table} ({','.join(map(identifier, columns))})")
        for key in ["initial", "copied"]:
            rows = spec[key]
            if not isinstance(rows, list) or any(
                not isinstance(row, list) or len(row) != len(columns) for row in rows
            ):
                raise ValueError(f"invalid {key} rows for {name}")
            for row in rows:
                for cell in row:
                    cell_key(cell)
        db.executemany(
            f"INSERT INTO {table} VALUES ({','.join('?' for _ in columns)})",
            spec[source],
        )
    db.commit()


def authorize(action, arg, function, database, trigger):
    dml = (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE)
    if action in dml or action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and function in (
        "abs",
        "coalesce",
        "count",
        "length",
        "lower",
        "max",
        "min",
        "sum",
        "upper",
    ):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def execute_transaction(db, statements):
    if not isinstance(statements, list) or not 1 <= len(statements) <= 64:
        raise ValueError("expected 1..64 SQL statements per commit")
    touched = set()

    def track(action, arg, function, database, trigger):
        if action in (
            sqlite3.SQLITE_INSERT,
            sqlite3.SQLITE_UPDATE,
            sqlite3.SQLITE_DELETE,
        ):
            touched.add(arg.lower())
        return authorize(action, arg, function, database, trigger)

    with db:
        db.execute("BEGIN")
        db.set_authorizer(track)
        try:
            for sql in statements:
                if not isinstance(sql, str) or not re.match(
                    r"\s*(INSERT|DELETE|UPDATE)\b", sql, re.IGNORECASE
                ):
                    raise ValueError("expected INSERT, DELETE or UPDATE")
                if db.execute(sql).description is not None:
                    raise ValueError("RETURNING is unsupported")
        finally:
            db.set_authorizer(None)
    return touched


def smallest_core(matches, all_cuts):
    """Minimum-cardinality subset whose cut masks have empty intersection."""
    for size in range(1, len(matches) + 1):
        for names in combinations(sorted(matches), size):
            common = all_cuts
            for name in names:
                common &= matches[name]
            if not common:
                return list(names)
    return []


def tradeoffs(matches, costs, cuts):
    """Return every nondominated repair, cheapest first, and its staleness."""
    frontier = []
    cheapest = None
    for cut in reversed(cuts):
        recopy = sorted(k for k, mask in matches.items() if not mask & (1 << cut))
        cost = sum(costs[k] for k in recopy)
        if cheapest is None or cost < cheapest:
            frontier.append(
                {
                    "cut": cut,
                    "commits_behind": cuts[-1] - cut,
                    "cost": cost,
                    "recopy": recopy,
                }
            )
            cheapest = cost
    return frontier[::-1]


def verify(spec, report):
    """Check an external report without sending its SQL to SQLite."""
    trusted = analyze(spec, incremental=False)
    # Re-derive the minimum conflict independently as a set-cover problem.
    cuts = set(range(len(spec["transactions"]) + 1))
    names = sorted(trusted["matches"])
    incompatible = {name: cuts - set(trusted["matches"][name]) for name in names}

    def covers(group):
        return set().union(*(incompatible[name] for name in group)) == cuts

    core = []
    if covers(names):
        core = next(
            list(group)
            for size in range(1, len(names) + 1)
            for group in combinations(names, size)
            if covers(group)
        )
    if core != trusted["minimum_conflict"]:
        raise ValueError("conflict cross-check failed")
    # Each cut is a possible exact target. Selecting a more recent cut at the
    # same or lower cost dominates an older one, even when rows differ.
    costs = {k: spec["tables"][k].get("cost", 1) for k in names}
    prices = {i: sum(costs[k] for k in names if i in incompatible[k]) for i in cuts}
    efficient = sorted(
        (price, i)
        for i, price in prices.items()
        if not any(j > i and c <= price for j, c in prices.items())
    )
    if efficient != [(p["cost"], p["cut"]) for p in trusted["frontier"]]:
        raise ValueError("frontier cross-check failed")
    repair = trusted["repair"]
    if (repair["cost"], repair["cut"]) != efficient[0]:
        raise ValueError("selected repair is dominated")
    if json.dumps(report, sort_keys=True, allow_nan=False) != json.dumps(
        trusted, sort_keys=True, allow_nan=False
    ):
        raise ValueError("report differs from trusted replay")
    return {
        "status": "verified",
        "cuts": len(cuts),
        "efficient_repairs": len(efficient),
        "compatible_after_omitting": {
            k: sorted(cuts.difference(*(incompatible[x] for x in core if x != k)))
            for k in core
        },
    }


def analyze(spec, *, incremental=True):
    tables, transactions = spec["tables"], spec["transactions"]
    if not isinstance(tables, dict) or not 1 <= len(tables) <= 16:
        raise ValueError("expected 1..16 tables")
    if not isinstance(transactions, list) or len(transactions) > 128:
        raise ValueError("expected up to 128 transactions")
    costs = {name: t.get("cost", 1) for name, t in tables.items()}
    if any(type(c) is not int or c <= 0 for c in costs.values()):
        raise ValueError("recopy costs must be positive integers")

    matches = dict.fromkeys(tables, 0)
    best = None
    possible = []
    remaining = 2_000_000
    ticks = 0

    def over_budget():
        nonlocal ticks
        ticks += 1
        return ticks > 5000

    # The authorizer reports writes at prepare time. Force a fresh prepare
    # even when adjacent commits contain identical SQL.
    with closing(sqlite3.connect(":memory:", cached_statements=0)) as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 262144)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 65536)
        db.execute("PRAGMA max_page_count=2048")
        db.execute("PRAGMA temp_store=MEMORY")
        db.set_progress_handler(over_budget, 1000)
        load(db, tables, "initial")
        observed = {name: bag(t["copied"]) for name, t in tables.items()}
        snapshot = {}
        changed = {name.lower() for name in tables}
        sizes = {}
        matching = {}
        for cut in range(len(transactions) + 1):
            if cut:
                changed = execute_transaction(db, transactions[cut - 1])
            # Shallow copies retain earlier versions at the winning cut.
            # Replace whole row lists and never mutate a cached snapshot.
            snapshot = snapshot.copy()
            replace = []
            for name in sorted(tables):
                if not incremental or name.lower() in changed:
                    rows = []
                    size = 0
                    for row in db.execute(f"SELECT * FROM {identifier(name)}"):
                        size += sum(len(cell_key(v)) for v in row)
                        if size > remaining:
                            raise ValueError("exceeded 2 MB replay budget")
                        rows.append(row)
                    snapshot[name] = rows
                    sizes[name] = size
                    matching[name] = bag(rows) == observed[name]
                # Charge the same logical bytes under both strategies.
                remaining -= sizes[name]
                if remaining < 0:
                    raise ValueError("exceeded 2 MB replay budget")
                if matching[name]:
                    matches[name] |= 1 << cut
                else:
                    replace.append(name)
            if not replace:
                possible.append(cut)
            cost = sum(costs[name] for name in replace)
            # Ascending cut order makes a tie prefer the newest snapshot.
            if best is None or cost <= best[0]:
                best = cost, cut, replace, snapshot

    cost, target, replace, snapshot = best
    patch = []
    for name in replace:
        table = identifier(name)
        patch.append({"sql": f"DELETE FROM {table};", "params": []})
        for row in snapshot[name]:
            # Preserve binary floats via bindings. SQLite may round SQL literals.
            marks = ",".join("?" for _ in row)
            patch.append(
                {"sql": f"INSERT INTO {table} VALUES ({marks});", "params": list(row)}
            )

    # Rebuild from the exported tables, never from the replay database.
    with closing(sqlite3.connect(":memory:")) as trial:
        load(trial, tables, "copied")
        for statement in patch:
            trial.execute(statement["sql"], statement["params"])
        for name, rows in snapshot.items():
            if bag(trial.execute(f"SELECT * FROM {identifier(name)}")) != bag(rows):
                raise RuntimeError(f"repair verification failed for {name}")

    cuts = range(len(transactions) + 1)
    return {
        "matches": {
            name: [i for i in cuts if mask & (1 << i)] for name, mask in matches.items()
        },
        "possible_cuts": possible,
        "frontier": tradeoffs(matches, costs, cuts),
        "minimum_conflict": []
        if possible
        else smallest_core(matches, (1 << len(cuts)) - 1),
        "repair": {
            "cut": target,
            "cost": cost,
            "recopy": replace,
            "statements": patch,
            "verified": True,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="demo or JSON file")
    parser.add_argument(
        "--verify",
        type=Path,
        metavar="REPORT",
        help="verify a saved report against the trusted input",
    )
    args = parser.parse_args()
    try:
        path = Path(args.input)
        if args.input == "demo":
            spec = DEMO
        else:
            if path.stat().st_size > 1_000_000:
                raise ValueError("input exceeds 1 MB")
            spec = json.loads(path.read_text(encoding="utf-8"))
        if args.verify:
            if args.verify.stat().st_size > 32_000_000:
                raise ValueError("report exceeds 32 MB")
            result = verify(spec, json.loads(args.verify.read_text(encoding="utf-8")))
        else:
            result = analyze(spec)
        print(json.dumps(result, indent=2))
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        sqlite3.Error,
        OSError,
    ) as error:
        sys.exit(f"cutledger: {error}")


if __name__ == "__main__":
    main()
