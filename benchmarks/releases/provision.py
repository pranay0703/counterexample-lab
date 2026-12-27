"""Audit provisioning once versus reselecting dictionaries for each USGS batch."""

import argparse
import json
import zlib
from pathlib import Path

from packets import messages
from trials import emit

from wirecaps import solve


def price(atoms, payloads, order=()):
    # Walk a prefix tree independently of the solver's permutation generator.
    # Measure every frame, including those the solver safely skipped.
    dictionary = "".join(atoms[i] for i in order).encode()
    lengths = []
    for data in payloads:
        compressor = zlib.compressobj(level=9, wbits=-15, zdict=dictionary)
        lengths.append(len(compressor.compress(data) + compressor.flush()))
    yield order, len(dictionary), lengths
    for i in range(len(atoms)):
        if i not in order:
            yield from price(atoms, payloads, (*order, i))


def budget(atoms, texts, batches, prices, cap):
    full = tuple(range(len(atoms)))

    # A policy is a sequence of (atom order, dictionary length, sizes)
    # triples. Charge each installation, including repeated dictionaries.
    def cost(rows):
        sizes = [n for _, _, block in rows for n in block]
        excess = [n - cap for n in sizes if n > cap]
        provisioned = sum(length for _, length, _ in rows)
        return len(excess), sum(excess), sum(sizes) + provisioned, provisioned

    def rank(row):
        return (*cost([row]), row[0])

    def select(block, table):
        spec = {"atoms": atoms, "files": [{"text": x, "cap": cap} for x in block]}
        report = solve(spec, objective="shared")
        row = min(table, key=rank)
        order, _, sizes = row
        plan = report["plan"]
        if (
            report["candidates"] != len(table)
            or (plan["order"], plan["dictionary_bytes"], plan["sizes"]) != row
            or plan["dictionary_hex"] != "".join(atoms[i] for i in order).encode().hex()
            or plan["payload"] != sum(sizes)
            or tuple(plan[k] for k in ("misses", "excess", "total", "dictionary_bytes"))
            != cost([row])
        ):
            raise ValueError("shared plan disagrees with exhaustive zlib")
        return row, report["streams"]

    best, measured = select(texts, prices)
    per_batch = []
    start = 0
    for batch in batches:
        end = start + len(batch)
        table = [(o, d, s[start:end]) for o, d, s in prices]
        per_batch.append(select(batch, table)[0])
        start = end

    policies = {
        "empty": [prices[0]],
        "fixed_six": [next(x for x in prices if x[0] == full)],
        "best_six": [min((x for x in prices if len(x[0]) == len(full)), key=rank)],
        "shared": [best],
        "per_batch": per_batch,
    }
    totals = {}
    for name, rows in policies.items():
        misses, excess, total, dictionaries = cost(rows)
        totals[name] = {
            "orders": [list(x[0]) for x in rows],
            "misses": misses,
            "excess": excess,
            "payload": total - dictionaries,
            "dictionaries": dictionaries,
            "total": total,
        }
    # Even a different dictionary for every frame cannot beat these misses.
    minima = [min(column) for column in zip(*(r[2] for r in prices), strict=True)]
    return {
        "unavoidable": [
            {"packet": i, "minimum": n} for i, n in enumerate(minima, 1) if n > cap
        ],
        "shared_streams": measured,
        "shared_sizes": best[2],
        "policies": totals,
    }


def compare():
    atoms, batches = messages()
    texts = [s for batch in batches for s in batch]
    prices = list(price(atoms, [s.encode() for s in texts]))
    if len({x[0] for x in prices}) != 1957 or len(prices) != 1957:
        raise ValueError("unexpected dictionary grammar")
    return {
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "messages": len(texts),
        "dictionaries": len(prices),
        "control_streams": len(prices) * len(texts),
        "comparison": {
            str(c): budget(atoms, texts, batches, prices, c) for c in (48, 64)
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = compare()
    if args.check:
        archive = json.loads(
            Path(__file__).with_name("provision-arm64.json").read_text()
        )
        for field, value in report.items():
            if archive[field] != value:
                raise ValueError(f"archived {field} differs, check zlib version")
        print("Verified both budgets and every selected packet size.")
    else:
        emit(report)
