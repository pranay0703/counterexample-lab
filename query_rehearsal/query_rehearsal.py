"""A Smaller Rehearsal. Reduce a performance regression to its indispensable rows."""

import argparse
import json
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


def reduce_fixture(spec):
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
    audit = []
    for n in range(len(keys) + 1):
        reasons = dict.fromkeys(
            ["answer", "baseline_plan", "candidate_plan", "delta"], 0
        )
        audit.append({"size": n, "excluded": reasons})
        for selection in combinations(keys, n):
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", help="trusted JSON fixture, demo, or a saved report with --replay"
    )
    parser.add_argument(
        "--replay",
        action="store_true",
        help="remeasure a saved reduced fixture at the recorded SQLite version",
    )
    args = parser.parse_args()
    try:
        path = (
            Path(__file__).with_name("listing.json")
            if args.input == "demo"
            else Path(args.input)
        )
        if path.stat().st_size > 2_000_000:
            raise ValueError("input exceeds 2 MB")
        data = json.loads(path.read_text())
        print(
            json.dumps(replay(data) if args.replay else reduce_fixture(data), indent=2)
        )
    except (ValueError, TypeError, KeyError, sqlite3.Error, OSError) as error:
        parser.error(str(error))
