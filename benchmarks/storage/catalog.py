"""Exercise actual SQLite queries and mixed-client imports on the USGS projection."""

import csv
import re
from collections import Counter
from pathlib import Path

from measure import compare

from query_rehearsal import reduce_fixture, rejection, subset
from rollword import handoffs, replay

ARCHIVE = Path(__file__).resolve().parents[2] / "watermarks/catalog/2025-01-01.csv"


def records():
    with ARCHIVE.open(encoding="utf-8") as f:
        header, *rows = csv.reader(f)
    if header != ["net", "id", "time", "updated"] or len(rows) != 149:
        raise ValueError("unexpected catalog layout")
    if len({row[1] for row in rows}) != len(rows) or any(
        len(row) != 4
        or any(not re.fullmatch(r"[A-Za-z0-9:.+-]+", cell) for cell in row)
        for row in rows
    ):
        raise ValueError("unexpected catalog field")
    return rows


def queries():
    rows = records()
    for start in range(0, len(rows), 10):
        panel = rows[start : start + 10]
        # The most frequent network in this contiguous batch, ties by first occurrence.
        label = Counter(row[0] for row in panel).most_common(1)[0][0]
        yield {
            "tables": {
                "events": {
                    "columns": ["net", "event", "origin", "updated"],
                    "rows": panel,
                }
            },
            "baseline": [{"table": "events", "columns": ["net", "event"]}],
            "candidate": [],
            "query": f"SELECT event FROM events WHERE net='{label}'",
            "min_step_delta": 6,
        }


def deletion_reduce(spec):
    """Complement-only delta debugging. Stop at a one-deletion fixed point."""
    original = compare(spec)
    threshold = spec["min_step_delta"]
    if rejection(original, original, threshold):
        raise ValueError("ineligible fixture")
    chosen = [("events", i) for i in range(len(spec["tables"]["events"]["rows"]))]
    granularity = 2
    while chosen:
        pieces = min(granularity, len(chosen))
        for j in range(pieces):
            start = j * len(chosen) // pieces
            stop = (j + 1) * len(chosen) // pieces
            smaller = chosen[:start] + chosen[stop:]
            observed = compare(subset(spec, smaller))
            if not rejection(observed, original, threshold):
                chosen = smaller
                granularity = max(2, pieces - 1)
                break
        else:
            if pieces == len(chosen):
                break
            granularity = min(len(chosen), 2 * pieces)
    return len(chosen)


def prepare_queries():
    specs = list(queries())

    def exact(prune):
        return [reduce_fixture(s, prune=prune)["kept_rows"] for s in specs]

    def deletion():
        return [deletion_reduce(s) for s in specs]

    sizes = exact(True)
    return {
        "required_rows": lambda: exact(True),
        "all_subsets": lambda: exact(False),
        "deletion": deletion,
    }, {
        "batch_sizes": [len(s["tables"]["events"]["rows"]) for s in specs],
        "minimum_rows": sizes,
        "minimum_gap": 6,
    }


def rollout():
    rows = records()
    # Schema and migration policy are modeled. IDs and both timestamps are real.
    schema = """CREATE TABLE events(id TEXT PRIMARY KEY, stamp TEXT NOT NULL);
    CREATE TABLE revisions(id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE, stamp TEXT NOT NULL);
    CREATE TABLE promised(id TEXT PRIMARY KEY);
    """
    schema += "".join(
        f"INSERT INTO events VALUES('{key}','{start}');" for _, key, start, _ in rows
    )
    operations = {}
    for _, key, _, stamp in rows[:3]:
        operations[key] = {
            "old": [f"INSERT OR REPLACE INTO events VALUES('{key}','{stamp}')"],
            "new": [
                f"INSERT INTO events VALUES('{key}','{stamp}') ON CONFLICT(id) DO UPDATE SET stamp=excluded.stamp",
                f"INSERT OR REPLACE INTO revisions VALUES('{key}','{stamp}')",
                f"INSERT OR IGNORE INTO promised VALUES('{key}')",
            ],
        }
    return {
        "schema": schema,
        "operations": operations,
        "observe": """SELECT NOT EXISTS (SELECT id FROM promised EXCEPT SELECT id FROM revisions) AS ok,
                         (SELECT count(*) FROM revisions) AS metadata,
                         (SELECT count(*) FROM promised) AS acknowledgments""",
    }


def prepare_rollout():
    scenario = rollout()
    report = handoffs(scenario, depth=3, fork=True)
    for proof in report["evidence"]:
        replay(scenario, proof)
    return {
        "backup": lambda: handoffs(scenario, depth=3, fork=True),
        "seed_sql": lambda: handoffs(scenario, depth=3),
    }, {
        "seed_rows": len(records()),
        "runs": report["runs"],
        "failing_prefixes": report["failing_prefixes"],
        "single_bans": report["single_bans"],
    }
