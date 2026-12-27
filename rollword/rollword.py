"""Find a shortest mixed-client invariant violation with two homogeneous controls."""

import argparse
import json
import sqlite3
from contextlib import closing
from itertools import product
from pathlib import Path

CLIENTS = ("old", "new")
DEMO = Path(__file__).with_name("demo.json")
MAX_RUNS = 5000


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != {"schema", "operations", "observe"}:
        raise ValueError("expected schema, operations and observe")
    ops = spec["operations"]
    if not isinstance(ops, dict) or not 1 <= len(ops) <= 16:
        raise ValueError("expected 1–16 operations")
    if not isinstance(spec["schema"], str) or not isinstance(spec["observe"], str):
        raise ValueError("schema and observe must be SQL strings")
    for name, versions in ops.items():
        if not name or not isinstance(versions, dict) or set(versions) != set(CLIENTS):
            raise ValueError(f"{name!r} must define old and new clients")
        for commands in versions.values():
            if (
                not isinstance(commands, list)
                or not commands
                or not all(isinstance(c, str) and c.strip() for c in commands)
            ):
                raise ValueError(f"{name!r} requires nonempty lists of SQL statements")


def observe(db, query, step):
    db.execute("PRAGMA query_only=ON")
    result = db.execute(query, {"step": step})
    names = [col[0] for col in result.description or ()]
    rows = result.fetchmany(2)
    db.execute("PRAGMA query_only=OFF")
    if len(rows) != 1 or not names or names[0] != "ok" or len(set(names)) != len(names):
        raise ValueError(
            "observe must return one row with unique columns starting with ok"
        )
    if type(rows[0][0]) is not int or rows[0][0] not in (0, 1):
        raise ValueError("ok must be integer 0 or 1")
    values = dict(zip(names, rows[0], strict=True))
    json.dumps(values, allow_nan=False)
    return values


def run(spec, word, route, *, template=None):
    """Return the committed prefix, stopping at the first invariant violation."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.set_progress_handler(lambda: 1, 1_000_000)
        db.execute("PRAGMA foreign_keys=ON")
        if template is None:
            db.executescript(spec["schema"])
        else:
            template.backup(db)
        trace = []
        for step, (name, client) in enumerate(zip(word, route, strict=True), 1):
            with db:
                db.execute("BEGIN")
                for statement in spec["operations"][name][client]:
                    db.execute(statement)
            values = observe(db, spec["observe"], step)
            trace.append({"operation": name, "client": client, "observed": values})
            if not values["ok"]:
                break
    return trace


def passed(trace):
    return bool(trace[-1]["observed"]["ok"])


def search(spec, depth=4, budget=MAX_RUNS):
    validate(spec)
    if not 1 <= depth <= 8 or not 1 <= budget <= MAX_RUNS:
        raise ValueError(f"depth must be 1–8 and budget 1–{MAX_RUNS}")
    runs = 0
    for size in range(2, depth + 1):
        for word in product(sorted(spec["operations"]), repeat=size):
            traces = {}
            for mode in (*CLIENTS, "mixed"):
                routes = (
                    product(CLIENTS, repeat=size)
                    if mode == "mixed"
                    else [(mode,) * size]
                )
                for route in routes:
                    if mode == "mixed" and len(set(route)) < 2:
                        continue
                    if runs >= budget:
                        return {
                            "status": "incomplete",
                            "runs": runs,
                            "completed_depth": size - 1,
                        }
                    traces[mode] = run(spec, word, route)
                    runs += 1
                    if mode == "mixed" and not passed(traces[mode]):
                        return {
                            "status": "witness",
                            "runs": runs,
                            "word": list(word),
                            "route": list(route),
                            "traces": traces,
                        }
                if mode != "mixed" and not passed(traces[mode]):
                    break
    return {"status": "bounded_clean", "runs": runs, "completed_depth": depth}


def replay(spec, witness):
    validate(spec)
    word, route = witness["word"], witness["route"]
    if not (
        isinstance(word, list)
        and isinstance(route, list)
        and 2 <= len(word) == len(route) <= 8
        and set(route) == set(CLIENTS)
    ):
        raise ValueError("invalid word or route")
    traces = {mode: run(spec, word, [mode] * len(word)) for mode in CLIENTS}
    traces["mixed"] = run(spec, word, route)
    if not (
        json.dumps(traces, sort_keys=True, allow_nan=False)
        == json.dumps(witness["traces"], sort_keys=True, allow_nan=False)
        and all(passed(traces[c]) for c in CLIENTS)
        and len(traces["mixed"]) == len(word)
        and not passed(traces["mixed"])
    ):
        raise ValueError("witness did not reproduce")
    return {"status": "reproduced", "word": word, "route": route}


def handoffs(spec, depth=4, budget=MAX_RUNS, *, fork=False):
    """Which single directed, operation-specific handoff bans stop every failure?"""
    validate(spec)
    if not 2 <= depth <= 8 or not 1 <= budget <= MAX_RUNS:
        raise ValueError(f"depth must be 2–8 and budget 1–{MAX_RUNS}")
    if not fork:
        return _scan(spec, depth, budget, None)
    with closing(sqlite3.connect(":memory:")) as template:
        template.set_progress_handler(lambda: 1, 1_000_000)
        template.execute("PRAGMA foreign_keys=ON")
        template.executescript(spec["schema"])
        if (
            template.in_transaction
            or template.execute("PRAGMA foreign_keys").fetchone() != (1,)
            or any(
                name != "main"
                for _, name, _ in template.execute("PRAGMA database_list")
            )
        ):
            raise ValueError(
                "fork requires a committed main schema with foreign keys enabled"
            )
        return _scan(spec, depth, budget, template)


def _scan(spec, depth, budget, template):
    # Within a deterministic scan only one copy of the initialized database
    # is needed. Each route still commits each request on a fresh connection.
    runs = failures = eligible = 0
    candidates = None
    evidence = []
    for size in range(2, depth + 1):
        for word in product(sorted(spec["operations"]), repeat=size):
            controls = {}
            for client in CLIENTS:
                if runs == budget:
                    return {
                        "status": "incomplete",
                        "completed_depth": size - 1,
                        "runs": runs,
                    }
                controls[client] = run(spec, word, [client] * size, template=template)
                runs += 1
                if not passed(controls[client]):
                    break
            else:
                eligible += 1
                for route in product(CLIENTS, repeat=size):
                    if len(set(route)) == 1:
                        continue
                    if runs == budget:
                        return {
                            "status": "incomplete",
                            "completed_depth": size - 1,
                            "runs": runs,
                        }
                    mixed = run(spec, word, route, template=template)
                    runs += 1
                    if passed(mixed) or len(mixed) < size:
                        # A failing proper prefix was counted in a previous layer.
                        continue
                    failures += 1
                    switches = {
                        (word[i - 1], route[i - 1], word[i], route[i])
                        for i in range(1, size)
                        if route[i - 1] != route[i]
                    }
                    remaining = (
                        switches if candidates is None else candidates & switches
                    )
                    if remaining != candidates:
                        evidence.append(
                            {
                                "word": list(word),
                                "route": list(route),
                                "traces": controls | {"mixed": mixed},
                            }
                        )
                    candidates = remaining
    return {
        "status": "complete",
        "depth": depth,
        "runs": runs,
        "eligible_words": eligible,
        "failing_prefixes": failures,
        "single_bans": [list(edge) for edge in sorted(candidates or ())],
        "evidence": evidence,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("demo")
    for name in ("search", "handoffs"):
        p = sub.add_parser(name)
        p.add_argument("scenario", type=Path)
        p.add_argument("--depth", type=int, default=4)
        p.add_argument("--budget", type=int, default=MAX_RUNS)
        if name == "handoffs":
            p.add_argument(
                "--fork",
                action="store_true",
                help="clone a deterministic main-only schema before each route",
            )
    p = sub.add_parser("replay")
    p.add_argument("scenario", type=Path)
    p.add_argument("witness", type=Path)
    args = parser.parse_args()
    try:
        spec = json.loads(getattr(args, "scenario", DEMO).read_text(encoding="utf-8"))
        if args.action == "replay":
            result = replay(spec, json.loads(args.witness.read_text(encoding="utf-8")))
        elif args.action == "handoffs":
            result = handoffs(spec, args.depth, args.budget, fork=args.fork)
        elif args.action == "demo":
            result = search(spec)
        else:
            result = search(spec, args.depth, args.budget)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
