"""Reduce a performance regression to its indispensable rows."""

import argparse
import json
import re
import sqlite3
from itertools import combinations
from pathlib import Path

from measure import VERSION, compare


def subset(spec, keys):
    keep = set(keys)
    result = {}
    for name, table in spec["tables"].items():
        result[name] = {
            **table,
            "rows": [row for i, row in enumerate(table["rows"]) if (name, i) in keep],
        }
    return {**spec, "tables": result}


def rejection(measured, original, threshold):
    if any(
        measured[c]["answer"] != original["baseline"]["answer"]
        for c in ("baseline", "candidate")
    ):
        return "answer"
    for config in ("baseline", "candidate"):
        if measured[config]["plan"] != original[config]["plan"]:
            return config + "_plan"
    if measured["delta"] < threshold:
        return "delta"
    return None


# Deliberately limited to one scalar column and a literal text equality.
# No DISTINCT, joins, aliases, rowid expressions, functions or collations.
_NAME = r"[a-zA-Z_][a-zA-Z_0-9]*"
_LOOKUP = re.compile(
    rf"\s*SELECT\s+({_NAME})\s+FROM\s+({_NAME})\s+WHERE\s+({_NAME})\s*=\s*'([a-zA-Z0-9_-]+)'\s*;?\s*",
    re.IGNORECASE | re.ASCII,
)


def required_keys(spec, original):
    """Prove mandatory row identities for untyped single-table point lookups."""
    match = _LOOKUP.fullmatch(spec["query"])
    if not match or len(spec["tables"]) != 1:
        return frozenset()
    projection, name, column, text = match.groups()
    table = spec["tables"].get(name)
    if not table or any(
        field not in table["columns"] for field in (projection, column)
    ):
        return frozenset()
    index = table["columns"].index(column)
    keys = frozenset(
        (name, i) for i, row in enumerate(table["rows"]) if row[index] == text
    )
    # Equality on a bare no-affinity column has BINARY text semantics.
    # A dropped hit reduces the result multiplicity even if values repeat.
    if len(keys) != len(original["baseline"]["answer"]):
        return frozenset()
    return keys


def reduce_fixture(spec, *, prune=True):
    original = compare(spec)
    threshold = spec["min_step_delta"]
    issue = rejection(original, original, threshold)
    if issue:
        raise ValueError(f"original fails requirement: {issue}")
    keys = [
        (name, i)
        for name in sorted(spec["tables"])
        for i in range(len(spec["tables"][name]["rows"]))
    ]
    required = required_keys(spec, original) if prune else frozenset()
    audit = []
    for n in range(len(keys) + 1):
        reasons = dict.fromkeys(
            ["answer", "baseline_plan", "candidate_plan", "delta"], 0
        )
        audit.append({"size": n, "excluded": reasons})
        for selection in combinations(keys, n):
            if required and not required.issubset(selection):
                reasons["answer"] += 1
                continue
            fixture = subset(spec, selection)
            measured = compare(fixture)
            issue = rejection(measured, original, threshold)
            if issue:
                reasons[issue] += 1
                continue
            return {
                "sqlite_version": VERSION,
                "original_rows": len(keys),
                "kept_rows": n,
                "retained": selection,
                "audit": audit,
                "delta": measured["delta"],
                "original": original,
                "reduced": measured,
                "fixture": fixture,
            }
    raise ValueError("failed to reproduce the original measurements")


def replay(report):
    if report["sqlite_version"] != VERSION:
        raise ValueError("SQLite version mismatch")
    result = compare(report["fixture"])
    if json.dumps(result, sort_keys=True) != json.dumps(
        report["reduced"], sort_keys=True
    ):
        raise ValueError("measurements changed on replay")
    if (
        result["baseline"]["answer"] != result["candidate"]["answer"]
        or result["delta"] < report["fixture"]["min_step_delta"]
    ):
        raise ValueError(
            "replayed fixture no longer meets the threshold or answer requirement"
        )
    return {"status": "reproduced", "sqlite_version": VERSION, "measurements": result}


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def verify(spec, report):
    """Reconstruct each candidate from trusted rows, ignoring the report's SQL."""
    if report["sqlite_version"] != VERSION:
        raise ValueError("SQLite version mismatch")
    if not isinstance(report, dict) or report.keys() != {
        "sqlite_version",
        "original_rows",
        "kept_rows",
        "retained",
        "audit",
        "delta",
        "original",
        "reduced",
        "fixture",
    }:
        raise ValueError("unexpected reduction report fields")
    original = compare(spec)
    threshold = spec["min_step_delta"]
    if rejection(original, original, threshold):
        raise ValueError("source does not reproduce the regression")
    if encoded(original) != encoded(report["original"]):
        raise ValueError("source measurements changed")
    keys = [
        (name, i)
        for name in sorted(spec["tables"])
        for i in range(len(spec["tables"][name]["rows"]))
    ]
    # A cardinality layer is tiny (at most 252 masks). Reconstruct the
    # declared lexicographic tie break independently of combinations().
    layers = [[] for _ in range(len(keys) + 1)]
    for mask in range(1 << len(keys)):
        layers[mask.bit_count()].append(
            [k for i, k in enumerate(keys) if mask & (1 << i)]
        )
    audit = []
    checked = 0
    for size, layer in enumerate(layers):
        reasons = dict.fromkeys(
            ("answer", "baseline_plan", "candidate_plan", "delta"), 0
        )
        audit.append({"size": size, "excluded": reasons})
        for ids in sorted(layer):
            selected = {
                name: {i for table, i in ids if table == name}
                for name in spec["tables"]
            }
            fixture = spec | {
                "tables": {
                    name: table
                    | {"rows": [table["rows"][i] for i in sorted(selected[name])]}
                    for name, table in spec["tables"].items()
                }
            }
            measured = compare(fixture)
            checked += 1
            issue = rejection(measured, original, threshold)
            if issue:
                reasons[issue] += 1
                continue
            for field, expected in {
                "retained": ids,
                "fixture": fixture,
                "original_rows": len(keys),
                "kept_rows": size,
                "reduced": measured,
                "delta": measured["delta"],
                "audit": audit,
            }.items():
                if encoded(report[field]) != encoded(expected):
                    raise ValueError(f"unverified reduction field: {field}")
            return {
                "status": "verified",
                "candidates_checked": checked,
                "minimum_rows": size,
                "sqlite_version": VERSION,
            }
    raise ValueError("no admissible subset")


def read_input(name):
    path = Path(__file__).with_name("listing.json") if name == "demo" else Path(name)
    if path.stat().st_size > 2_000_000:
        raise ValueError("input exceeds 2 MB")
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", help="trusted JSON fixture, demo, or a saved report with --replay"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--replay",
        action="store_true",
        help="remeasure a trusted report without checking minimality",
    )
    mode.add_argument(
        "--verify",
        metavar="REPORT",
        help="audit REPORT using only SQL from the trusted input",
    )
    args = parser.parse_args()
    try:
        data = read_input(args.input)
        if args.verify:
            result = verify(data, read_input(args.verify))
        else:
            result = replay(data) if args.replay else reduce_fixture(data)
        print(json.dumps(result, indent=2))
    except (ValueError, TypeError, KeyError, sqlite3.Error, OSError) as error:
        parser.error(str(error))
