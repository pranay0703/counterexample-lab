"""Compare four real reduction kernels and two independent tree counters."""

import argparse
import json
import math
import platform
import sys
from fractions import Fraction
from pathlib import Path
from statistics import median
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from field.station import DIGEST, YEARS, read  # noqa: E402
from native import compare_kernels, verify  # noqa: E402


def ordered_tree(start, n, index):
    """Decode one tree rank in the order of the NumPy Cartesian products."""
    if n == 1:
        return [start]
    for width in range(1, n):
        left = math.comb(2 * width - 2, width - 1) // width
        right = math.comb(2 * (n - width) - 2, n - width - 1) // (n - width)
        if index < left * right:
            i, j = divmod(index, right)
            return (
                ordered_tree(start, width, i)
                + ordered_tree(start + width, n - width, j)
                + [-1]
            )
        index -= left * right
    raise ValueError("invalid index")


def tree_bits(rows):
    """Build one result column per binary tree. Equal sums remain distinct."""
    import numpy as np

    a = np.asarray(rows, dtype=np.float64, order="C")
    m, n = a.shape
    if not 2 <= n <= 12 or not 1 <= m <= 32:
        raise ValueError("this oracle accepts 2..12 columns and 1..32 rows")
    values = {(i, i + 1): a[:, i : i + 1] for i in range(n)}
    for width in range(2, n + 1):
        for i in range(n - width + 1):
            j = i + width
            pieces = []
            for k in range(i + 1, j):
                # Broadcast across both lists of tree ranks, independently per year.
                subtotal = np.add(values[i, k][:, :, None], values[k, j][:, None, :])
                pieces.append(subtotal.reshape(m, -1))
            values[i, j] = np.concatenate(pieces, axis=1)
    return values[0, n].view(np.uint64)


def enumerate_numpy(rows, targets):
    """Count common trees after each new observation."""
    import numpy as np

    all_bits = tree_bits(rows)
    n = len(rows[0])
    result = {}
    for name, sums in targets.items():
        wanted = np.asarray(sums, dtype=np.float64).view(np.uint64)
        compatible = all_bits == wanted[:, None]
        np.logical_and.accumulate(compatible, axis=0, out=compatible)
        prefix = compatible.sum(axis=1).tolist()
        matches = np.flatnonzero(compatible[-1])
        report = {
            "searched": all_bits.shape[1],
            "prefix_matches": prefix,
            "compatible_count": len(matches),
            "postfix": ordered_tree(0, n, int(matches[0])) if len(matches) else [],
        }
        panel = [{"x": x, "sum": y} for x, y in zip(rows, sums, strict=True)]
        report["witness"] = verify(panel, report)
        result[name] = report
    return result


def measurements(rows, torch_enabled):
    import numpy as np

    methods = {
        "numpy.sum": lambda row: float(np.sum(np.asarray(row, dtype=np.float64))),
        "python.sum": sum,
        "math.fsum": math.fsum,
    }
    versions = {"python": platform.python_version(), "numpy": np.__version__}
    if torch_enabled:
        import torch

        torch.set_num_threads(1)
        methods["torch.sum"] = lambda row: (
            torch.tensor(row, dtype=torch.float64, device="cpu").sum().item()
        )
        versions["torch"] = str(torch.__version__)
    results = {name: [f(r) for r in rows] for name, f in methods.items()}
    # Round the exact rational sum of the actual binary64 *inputs* once.
    exact = [float(sum(map(Fraction, r))) for r in rows]
    stats = {}
    for name, values in results.items():
        errors = [abs(v - x) / math.ulp(x) for v, x in zip(values, exact, strict=True)]
        stats[name] = {
            "correctly_rounded": errors.count(0),
            "max_ulp": max(errors),
            "different_years": [
                y for y, e in zip(YEARS, errors, strict=True) if e != 0
            ],
        }
    return versions, results, stats


def benchmark(engine, torch_enabled, repeats):
    rows = read()
    versions, targets, stats = measurements(rows, torch_enabled)
    batches = [
        (rows[i : i + 8], {name: ys[i : i + 8] for name, ys in targets.items()})
        for i in range(0, len(rows), 8)
    ]
    methods = {
        "numpy_exhaustive": enumerate_numpy,
        "cpp_interval": lambda x, y: compare_kernels(x, y, engine),
    }

    def time_case(inputs):
        samples = {key: [] for key in methods}
        expected = None
        for i in range(repeats + 1):
            for key in list(methods)[:: (-1 if i % 2 else 1)]:
                t0 = perf_counter_ns()
                reports = [methods[key](x, y) for x, y in inputs]
                elapsed = perf_counter_ns() - t0
                if i:
                    samples[key].append(elapsed)
                actual = {k: [r[k]["prefix_matches"] for r in reports] for k in targets}
                if expected is not None and actual != expected:
                    raise RuntimeError("tree counters disagree")
                expected = actual
        return expected, {
            k: {"ns": v, "median_ns": median(v)} for k, v in samples.items() if v
        }

    windows, window_times = time_case(batches)
    full, full_times = time_case([(rows, targets)])
    output = {
        "versions": versions,
        "fixture_sha256": DIGEST,
        "kernels": stats,
        "years": [[y, y + 7] for y in YEARS[::8]],
        "trees_per_batch": math.comb(22, 11) // 12,
        "compatible": {k: [curve[-1] for curve in v] for k, v in windows.items()},
        "all_years": {k: v[0] for k, v in full.items()},
        "outputs_hex": {k: list(map(float.hex, v)) for k, v in targets.items()},
    }
    if repeats:
        output["timings"] = {"four_groups": window_times, "all_years": full_times}
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--torch", action="store_true")
    p.add_argument("--repeats", type=int, default=0, choices=(0, 2, 4, 6, 8, 10, 12))
    args = p.parse_args()
    print(
        json.dumps(benchmark(args.engine.resolve(), args.torch, args.repeats), indent=2)
    )
