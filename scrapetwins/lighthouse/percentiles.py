"""Check all four Lighthouse p50/p90/p95/p99 intervals against threshold inversion."""

import argparse
import gzip
import hashlib
import json
import platform
import sys
from decimal import Decimal
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from derive import DIGESTS, HERE, aggregate, durations

sys.path.insert(0, str(HERE.parent))
from observed import contributions, parse  # noqa: E402
from quantiles import bounds  # noqa: E402

REQUESTED = (50, 90, 95, 99)


def inverse(spec, percentiles):
    """Search cumulative-count bounds for each quantile. Reuse repeated thresholds."""
    ranges, _, windows = parse(spec)
    size = spec["rows"][-1][0]
    memo = {}

    def endpoint(k, side):
        left, right = -1, spec["maximum"]
        while right - left > 1:
            t = (left + right) // 2
            if t not in memo:
                totals = map(
                    sum,
                    zip(*(contributions(ranges, t, w) for w in windows), strict=True),
                )
                memo[t] = tuple(size - n for n in totals)
            if memo[t][side] >= k:
                right = t
            else:
                left = t
        return right

    result = []
    for p in percentiles:
        k = (p * size + 99) // 100
        result.append(
            {
                "percentile": p,
                "rank": k,
                "minimum": endpoint(k, 0),
                "maximum": endpoint(k, 1),
            }
        )
    return result


def vectorized(spec, percentiles):
    """Evaluate all relevant integer distances in NumPy for each requested bucket."""
    import numpy as np

    ranges, _, windows = parse(spec)
    edges = [0, *spec["rows"][-1][2:], spec["rows"][-1][0]]
    counts = np.array([w.counts for w in windows], dtype=np.int64)
    sums = np.array([w.total for w in windows])
    low, high = (counts @ np.array(ranges, dtype=np.int64)).T
    spare = np.stack((high - sums, sums - low))
    if np.any(spare < 0):
        raise ValueError("infeasible duration")
    cached = {}
    answer = []
    for p in percentiles:
        k = (edges[-1] * p + 99) // 100
        j = next(i for i, n in enumerate(edges[1:]) if n >= k)
        a, b = ranges[j]
        if b - a > 3000:
            raise ValueError("grid comparator limited to capture domain")
        if j not in cached:
            nonempty = counts[:, j] > 0
            n = counts[nonempty, j]
            d = np.arange(1, b - a + 1)
            cached[j] = np.minimum(n[None, :, None], spare[:, nonempty, None] // d).sum(
                axis=1
            )
        before, after = cached[j]
        answer.append(
            {
                "percentile": p,
                "rank": k,
                "minimum": b - int(np.count_nonzero(before >= k - edges[j])),
                "maximum": a + int(np.count_nonzero(after >= edges[j + 1] - k + 1)),
            }
        )
    return answer


def holdout(folder, transcripts):
    result = {}
    for name, digest in DIGESTS.items():
        raw = (folder / f"{name}.gz").read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("trace digest mismatch")
        values = durations(json.loads(gzip.decompress(raw), parse_float=Decimal))
        if aggregate(values) != transcripts[name]:
            raise ValueError("transcript mismatch")
        values.sort()
        result[name] = [values[(p * len(values) + 99) // 100 - 1] for p in REQUESTED]
    return result


def trial(source, check):
    import numpy as np

    cases = {n: json.loads((HERE / f"{n}.json").read_text()) for n in DIGESTS}
    archived = HERE / "percentiles-arm64.json"
    actual = (
        holdout(source, cases)
        if source
        else json.loads(archived.read_text())["held_out"]
    )
    for spec in cases.values():
        del spec["observed_slow"]
    methods = {"capacity": bounds, "threshold": inverse, "numpy_grid": vectorized}
    samples = {m: [] for m in methods}
    expected = None
    orders = list(permutations(methods))
    for i, order in enumerate([tuple(methods)] + ([] if check else orders * 4)):
        for method in order:
            start = perf_counter_ns()
            answer = {n: methods[method](s, REQUESTED) for n, s in cases.items()}
            elapsed = perf_counter_ns() - start
            if expected is None:
                expected = answer
            if answer != expected:
                raise RuntimeError("percentile bounds disagree")
            if i:
                samples[method].append(elapsed)
    for name, batch in expected.items():
        for row, v in zip(batch, actual[name], strict=True):
            if not row["minimum"] <= v <= row["maximum"]:
                raise ValueError("held-out value outside interval")
    if check and expected != json.loads(archived.read_text())["intervals"]:
        raise ValueError("archive interval mismatch")
    return {
        "python": platform.python_version(),
        "arch": platform.machine(),
        "numpy": np.__version__,
        "held_out": actual,
        "intervals": expected,
        "samples_ns": samples,
        "median_ns": {k: median(v) for k, v in samples.items() if v},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--source", type=Path, help="directory of original pinned NAME.gz files"
    )
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    print(json.dumps(trial(args.source, args.check), indent=2))
