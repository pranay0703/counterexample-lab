"""Find the smallest shared zlib dictionary for held-out USGS messages."""

import argparse
import csv
import json
import zlib
from itertools import permutations

from trials import ROOT, emit, trial

from wirecaps import encode, solve


def messages():
    with (ROOT / "watermarks/catalog/2025-01-01.csv").open(encoding="utf-8") as f:
        rows = [json.dumps(r, separators=(",", ":")) for r in csv.DictReader(f)]
    if len(rows) != 149:
        raise ValueError("unexpected catalog length")
    return rows[:6], [rows[i : i + 10] for i in range(6, len(rows), 10)]


def solve_block(atoms, batch, cap):
    out = solve(
        {"atoms": atoms, "files": [{"text": text, "cap": cap} for text in batch]}
    )
    if "solution" in out:
        order = out["solution"]["order"]
        sizes = out["solution"]["sizes"]
    else:
        order = out["minimum_extra_bytes"]["order"]
        sizes = out["minimum_extra_bytes"]["sizes"]
    return order, sizes, out["measured"]


def exhaustive(atoms, batch, cap):
    # Independent ranking. Feasible orders need zero concession. Otherwise
    # minimize total extra bytes, worst excess and the number of violations.
    data = list(map(str.encode, batch))
    best = None
    for k in range(len(atoms) + 1):
        for order in permutations(range(len(atoms)), k):
            d = "".join(atoms[i] for i in order).encode()
            sizes = [len(encode(x, d)) for x in data]
            extra = [max(0, n - cap) for n in sizes]
            score = (
                sum(extra),
                max(extra),
                sum(x > 0 for x in extra),
                len(d),
                sum(sizes),
                order,
                sizes,
            )
            if best is None or score < best:
                best = score
    return best[-2:]


def run(repeats):
    atoms, blocks = messages()
    data = [text.encode() for batch in blocks for text in batch]
    full = "".join(atoms).encode()
    controls = {
        "empty": [len(encode(x, b"")) for x in data],
        "all_six": [len(encode(x, full)) for x in data],
    }
    try:
        from compression import zstd
    except ImportError:
        pass
    else:
        dictionary = zstd.ZstdDict(full, is_raw=True)
        sizes = []
        for x in data:
            blob = zstd.compress(x, level=9, zstd_dict=dictionary)
            if zstd.decompress(blob, zstd_dict=dictionary) != x:
                raise ValueError("Zstandard roundtrip failed")
            sizes.append(len(blob))
        controls["zstd_frame"] = sizes
    result = {}
    for cap in (48, 64):

        def optimized(cap=cap):
            return [solve_block(atoms, batch, cap)[:2] for batch in blocks]

        def baseline(cap=cap):
            return [exhaustive(atoms, batch, cap) for batch in blocks]

        plans = [solve_block(atoms, batch, cap) for batch in blocks]
        expected = [item[:2] for item in plans]
        timings = trial(
            {"layered": optimized, "exhaustive": baseline}, expected, repeats
        )
        optimized_sizes = [n for _, sizes, _ in plans for n in sizes]
        stats = {
            key: {
                "bytes": sum(sizes),
                "largest": max(sizes),
                "misses": sum(n > cap for n in sizes),
            }
            for key, sizes in {**controls, "chosen": optimized_sizes}.items()
        }
        result[cap] = {
            "blocks": len(blocks),
            "stats": stats,
            "orders": [order for order, _, _ in plans],
            "dictionaries_measured": sum(n for _, _, n in plans),
            "dictionary_bytes": [
                sum(len(atoms[i].encode()) for i in order) for order, _, _ in plans
            ],
            **timings,
        }
    return {
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "messages": len(data),
        "comparison": result,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repeats", type=int, choices=(2, 4, 6, 8), default=6)
    emit(run(p.parse_args().repeats))
