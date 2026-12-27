"""Small paired trials, deterministic method order, check results after each call."""

import json
import platform
import sys
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("mergegrid", "buildbraid", "intenttags", "wirecaps"):
    sys.path.insert(0, str(ROOT / pkg))


def trial(runners, expected, repeats):
    orders = list(permutations(runners))
    if repeats < 1 or repeats % len(orders):
        raise ValueError("choose a multiple of the number of runner permutations")
    samples = {method: [] for method in runners}
    for i in range(repeats + 1):
        for name in orders[i % len(orders)]:
            start = perf_counter_ns()
            answer = runners[name]()
            elapsed = perf_counter_ns() - start
            if answer != expected:
                raise RuntimeError(f"{name}: disagreement with independent control")
            if i:
                samples[name].append(elapsed)
    return {"ns": samples, "median_ns": {k: median(v) for k, v in samples.items()}}


def emit(data):
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "machine": platform.machine(),
                "system": platform.system(),
                **data,
            },
            indent=2,
            allow_nan=False,
        )
    )
