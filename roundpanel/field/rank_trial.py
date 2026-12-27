"""Replay the single 32-year attribution query against four archived targets."""

import argparse
import json
import math
import platform
import sys
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from field.experiment import enumerate_numpy, ordered_tree, tree_bits  # noqa: E402
from field.station import DIGEST, read  # noqa: E402
from native import compare_kernels, compare_ranks, verify  # noqa: E402


def filter_numpy(rows, targets):
    """Alternate NumPy comparison. Filter rank indices instead of building prefix masks."""
    import numpy as np

    sums = tree_bits(rows)
    result = {}
    for name, values in targets.items():
        prefix = []
        active = np.arange(sums.shape[1])
        for bits, wanted in zip(sums, np.asarray(values).view(np.uint64), strict=True):
            active = active[bits[active] == wanted]
            prefix.append(len(active))
        report = {
            "searched": sums.shape[1],
            "compatible_count": len(active),
            "prefix_matches": prefix,
            "postfix": ordered_tree(0, len(rows[0]), int(active[0]))
            if len(active)
            else [],
        }
        panel = [{"x": r, "sum": v} for r, v in zip(rows, values, strict=True)]
        report["witness"] = verify(panel, report)
        result[name] = report
    return result


def compare(engine):
    import numpy as np

    rows = read()
    source = json.loads((ROOT / "field/macos-arm64.json").read_text())
    targets = {
        name: list(map(float.fromhex, hexes))
        for name, hexes in source["outputs_hex"].items()
    }
    runners = {
        "interval": compare_kernels,
        "rank": compare_ranks,
        "numpy": lambda r, t, _: enumerate_numpy(r, t),
        "numpy_filter": lambda r, t, _: filter_numpy(r, t),
    }
    samples = {name: [] for name in runners}
    witnesses = {}
    for trial, order in enumerate([tuple(runners), *permutations(runners)]):
        for method in order:
            start = perf_counter_ns()
            report = runners[method](rows, targets, engine)
            elapsed = perf_counter_ns() - start
            if {n: r["prefix_matches"] for n, r in report.items()} != source[
                "all_years"
            ]:
                raise ValueError(f"{method} disagrees with archive")
            for name, item in report.items():
                if item["searched"] != math.comb(22, 11) // 12:
                    raise ValueError("tree count drift")
                if (
                    method != "interval"
                    and witnesses.setdefault(name, item["witness"]) != item["witness"]
                ):
                    raise ValueError("rank witnesses differ")
            if trial:
                samples[method].append(elapsed)
    return {
        "environment": {
            "arch": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "fixture_sha256": DIGEST,
        "targets": list(targets),
        "samples_ns": samples,
        "median_ns": {name: median(times) for name, times in samples.items()},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(compare(args.engine.resolve()), indent=2))
