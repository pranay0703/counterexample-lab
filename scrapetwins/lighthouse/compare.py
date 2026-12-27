"""Compare paired observed-histogram inversions in memory with HiGHS."""

import os

# ruff: noqa: E402
# Set native thread budgets before loading any scientific library.

for variable in (
    "OMP_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
):
    os.environ[variable] = "1"

import argparse
import json
import platform
import sys
import warnings
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np
import scipy
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.optimize._highspy import _core
from scipy.sparse import block_diag, coo_array

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lighthouse.derive import DIGESTS  # noqa: E402
from observed import analyze, parse, replay  # noqa: E402


def solve(spec):
    """Independent integer model. Each variable counts observations in one cell."""
    ranges, t, windows = parse(spec)
    cells = []
    for i, (a, b) in enumerate(ranges):
        if a <= t < b:
            cells.extend([(i, a, t), (i, t + 1, b)])
        else:
            cells.append((i, a, b))
    width = len(cells)
    matrix = np.zeros((len(ranges) + 2, width))
    for col, (bucket, lo, hi) in enumerate(cells):
        matrix[bucket, col] = 1
        matrix[-2:, col] = lo, hi
    # The two independent objectives share the same sparse matrix.
    linear = block_diag([coo_array(matrix)] * len(windows), format="csc")
    lower = [v for w in windows for v in (*w.counts, -np.inf, w.total)]
    upper = [v for w in windows for v in (*w.counts, w.total, np.inf)]
    caps = np.array([w.counts[i] for w in windows for i, _, _ in cells])
    objective = np.tile([int(lo > t) for _, lo, _ in cells], len(windows))
    constraints = LinearConstraint(linear, lower, upper)
    bounds = Bounds(np.zeros_like(caps), caps)
    answer = {"requests": spec["rows"][-1][0], "windows": [{} for _ in windows]}
    for side, sign in (("min", 1), ("max", -1)):
        # SciPy forwards the HiGHS 'threads' option with a warning.
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message="Unrecognized options detected.*threads",
                category=RuntimeWarning,
            )
            result = milp(
                sign * objective,
                integrality=1,
                bounds=bounds,
                constraints=constraints,
                options={"threads": 1, "mip_rel_gap": 0.0, "time_limit": 10.0},
            )
        if not result.success or not np.allclose(
            result.x, np.rint(result.x), rtol=0, atol=1e-6
        ):
            raise RuntimeError(
                f"HiGHS did not certify an integer solution: {result.message}"
            )
        numbers = np.rint(result.x).astype(np.int64)
        answer[side + "_slow"] = int(objective @ numbers)
        for window, out, counts in zip(
            windows,
            answer["windows"],
            numbers.reshape((-1, width)).tolist(),
            strict=True,
        ):
            # Construct a witness by filling durations from the top down.
            discount = (
                sum(n * b for n, (_, _, b) in zip(counts, cells, strict=True))
                - window.total
            )
            values = []
            for n, (_, a, b) in zip(counts, cells, strict=True):
                if n:
                    amount = min(discount, n * (b - a))
                    q, r = divmod(amount, n)
                    if r:
                        values.append([b - q - 1, r])
                    values.append([b - q, n - r])
                    discount -= amount
            if discount:
                raise RuntimeError("nonzero witness residual")
            out[side] = values
    return answer


def benchmark(rounds):
    captures = {}
    holdout = {}
    for name in DIGESTS:
        spec = json.loads((HERE / f"{name}.json").read_text())
        holdout[name] = spec.pop("observed_slow")
        captures[name] = spec
    engines = {"direct": analyze, "scipy_highs": solve}

    def batch(engine):
        outputs = {}
        for name, spec in captures.items():
            result = engine(spec)
            replay(spec, result)
            outputs[name] = [result["min_slow"], result["max_slow"]]
        return outputs

    reference = batch(analyze)
    for name, (lo, hi) in reference.items():
        if not lo <= holdout[name] <= hi:
            raise ValueError("observed count outside feasible interval")
    if batch(solve) != reference:
        raise RuntimeError("HiGHS disagrees with direct bounds")
    samples = {method: [] for method in engines}
    for i in range(rounds):
        for name in engines if i % 2 == 0 else reversed(engines):
            start = perf_counter_ns()
            answer = batch(engines[name])
            elapsed = perf_counter_ns() - start
            if answer != reference:
                raise RuntimeError(f"answer drift in {name}")
            samples[name].append(elapsed)
    return {
        "environment": {
            "os": platform.system(),
            "arch": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "highs": _core._Highs().version(),
            "threads": 1,
        },
        "bounds": reference,
        "observed": holdout,
        "ns_per_four_captures": samples,
        "median_ns": {k: median(v) for k, v in samples.items()},
        "highs_over_direct": round(
            median(samples["scipy_highs"]) / median(samples["direct"]), 2
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=20)
    args = parser.parse_args()
    if args.pairs not in range(2, 101, 2):
        parser.error("choose an even number of paired calls from 2 through 100")
    print(json.dumps(benchmark(args.pairs), indent=2))
