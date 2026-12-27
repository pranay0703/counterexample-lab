"""Reproduce table-by-table copies of a Git line-change index."""

import csv
import io
import subprocess
from collections import Counter
from pathlib import Path

from cutledger import analyze, verify

HERE = Path(__file__).resolve().parent
SOURCE = "ddacaedb6d62381275b5814fe5cae44adc8204e0"
ARCHIVE = HERE / "changes.csv"


def extract():
    """Keep only commit order and line counts by top-level directory."""
    raw = subprocess.check_output(
        [
            "git",
            "log",
            "--first-parent",
            "--reverse",
            "--format=@%H",
            "--no-renames",
            "--no-ext-diff",
            "--no-textconv",
            "--numstat",
            SOURCE,
        ],
        cwd=HERE,
        text=True,
    )
    rows = {}
    for line in raw.splitlines():
        if not line:
            continue
        if line.startswith("@"):
            order = len(rows) + 1
            rows[order] = Counter()
            continue
        plus, minus, path = line.split("\t", 2)
        if plus == "-":
            continue
        group = path.partition("/")[0] if "/" in path else "root"
        rows[order][group] += int(plus) - int(minus)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["commit", "area", "net_lines"])
    for order, counts in rows.items():
        for group, delta in sorted(counts.items()):
            writer.writerow([order, group, delta])
    return out.getvalue()


def scenario():
    # The analyzer accepts 16 tables. Materialize the 15 busiest areas and
    # combine the long tail, without discarding any recorded line changes.
    with ARCHIVE.open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    popular = Counter(row["area"] for row in rows)
    names = sorted(popular, key=lambda k: (-popular[k], k))[:15]
    transactions = [Counter() for _ in range(max(int(row["commit"]) for row in rows))]
    for row in rows:
        area = row["area"]
        slot = names.index(area) if area in names else 15
        transactions[int(row["commit"]) - 1][f"area{slot:02}"] += int(row["net_lines"])
    # Copy each shard after a different commit, equally spaced over the log.
    tables = {}
    expected = {}
    for i in range(16):
        key = f"area{i:02}"
        history = [0]
        for tx in transactions:
            history.append(history[-1] + tx[key])
        value = history[i * len(transactions) // 15]
        tables[key] = {"initial": [[0]], "columns": ["lines"], "copied": [[value]]}
        expected[key] = [i for i, n in enumerate(history) if n == value]
    sql = [
        [f"UPDATE {name} SET lines=lines+({delta})" for name, delta in tx.items()]
        for tx in transactions
    ]
    return {"tables": tables, "transactions": sql}, expected


def prepare():
    spec, expected = scenario()
    result = analyze(spec)
    if result["matches"] != expected:
        raise RuntimeError("SQLite snapshots differ from integer prefix sums")
    verify(spec, result)
    queries = len(spec["tables"]) + sum(map(len, spec["transactions"]))
    return {
        "incremental": lambda: analyze(spec),
        "full_scan": lambda: analyze(spec, incremental=False),
    }, {
        "cuts": len(spec["transactions"]) + 1,
        "tables": len(expected),
        "refreshed_tables": queries,
        "minimum_conflict": result["minimum_conflict"],
        "recopy_count": result["repair"]["cost"],
        "best_cut": result["repair"]["cut"],
    }
