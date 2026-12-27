"""Check two-year sums against an integer oracle and measure process reuse."""

import argparse
import json
import math
import platform
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent / "benchmarks")]
from field.station import DIGEST, read  # noqa: E402
from integer_oracle import distribution  # noqa: E402
from native import compare_kernels, compare_panels  # noqa: E402


def paired_rows():
    annual = read()
    return [a + b for a, b in zip(annual[::2], annual[1::2], strict=True)]


def split(rows, targets, size):
    return [
        (rows[i : i + size], {key: v[i : i + size] for key, v in targets.items()})
        for i in range(0, len(rows), size)
    ]


def on_lattice(value):
    """Encode exact multiples of 2^-44 in [0, 2^16] without floating arithmetic."""
    a, b = value.as_integer_ratio()
    q, r = divmod(a << 44, b)
    if r or not 0 <= q <= 2**60:
        raise ValueError("value outside the exact station lattice")
    return q


def check_integer(groups, reports):
    for (rows, targets), report in zip(groups, reports, strict=True):
        seen = {}
        for name, values in targets.items():
            key = tuple(values)
            if key not in seen:
                panel = [
                    {"x": list(map(on_lattice, row)), "sum": on_lattice(y)}
                    for row, y in zip(rows, values, strict=True)
                ]
                seen[key] = distribution(panel)
            for field, value in seen[key].items():
                if report[name][field] != value:
                    raise RuntimeError(f"integer check failed for {name} on {field}")


def timed(groups, engine, repeats, exhaustive=False):
    runners = {
        "separate": lambda: [compare_kernels(x, y, engine) for x, y in groups],
        "combined": lambda: compare_panels(groups, engine),
    }
    if exhaustive:
        from field.experiment import enumerate_numpy

        runners["numpy_exhaustive"] = lambda: [enumerate_numpy(x, y) for x, y in groups]
    timings = {name: [] for name in runners}
    expected = None
    for i in range(repeats + 1):
        keys = list(runners)
        offset = i % len(keys)
        for key in keys[offset:] + keys[:offset]:
            start = perf_counter_ns()
            reports = runners[key]()
            elapsed = perf_counter_ns() - start
            if i:
                timings[key].append(elapsed)
            if key == "numpy_exhaustive":
                for actual, reference in zip(reports, expected, strict=True):
                    for name in reference:
                        if (
                            actual[name]["prefix_matches"]
                            != reference[name]["prefix_matches"]
                        ):
                            raise RuntimeError("NumPy disagrees on prefix counts")
                continue
            if expected is not None and expected != reports:
                raise RuntimeError("process reuse changed results")
            expected = reports
    return expected, {
        k: {"ns": v, "median_ns": median(v)} for k, v in timings.items() if v
    }


def experiment(engine, repeats):
    import numpy as np

    archive = json.loads((ROOT / "field/macos-arm64.json").read_text())
    annual = {k: list(map(float.fromhex, v)) for k, v in archive["outputs_hex"].items()}
    groups = split(read(), annual, 8)
    short, short_timing = timed(groups, engine, repeats, exhaustive=True)
    for name in annual:
        if [r[name]["compatible_count"] for r in short] != archive["compatible"][name]:
            raise RuntimeError(f"annual archive mismatch for {name}")

    rows = paired_rows()
    targets = {
        "numpy.sum": [float(np.sum(row, dtype=np.float64)) for row in rows],
        "math.fsum": list(map(math.fsum, rows)),
    }
    groups = split(rows, targets, 2)
    long, long_timing = timed(groups, engine, repeats)
    check_integer(groups, long)
    return {
        "fixture_sha256": DIGEST,
        "versions": {"numpy": np.__version__, "python": platform.python_version()},
        "trees_per_long_panel": math.comb(46, 23) // 24,
        "outputs_hex": {k: list(map(float.hex, v)) for k, v in targets.items()},
        "panels": [
            {
                "start_year": 1990 + 4 * i,
                "states": panel["numpy.sum"]["states"],
                "combinations": panel["numpy.sum"]["combinations"],
                "root_signatures": panel["numpy.sum"]["root_signatures"],
                "matches": {key: r["compatible_count"] for key, r in panel.items()},
            }
            for i, panel in enumerate(long)
        ],
        "timings": {"annual": short_timing, "biennial": long_timing},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--repeats", type=int, choices=(0, 6, 12), default=0)
    args = parser.parse_args()
    print(json.dumps(experiment(args.engine.resolve(), args.repeats), indent=2))
