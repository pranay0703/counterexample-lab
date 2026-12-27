"""Paired comparisons on recorded CPython traces and verified station observations."""
# ruff: noqa: E402

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from itertools import groupby, permutations
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns

from inputs import DIGEST, ROOT, low_water, profiles, sheets, water_windows

for name in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "MKL_NUM_THREADS",
):
    os.environ[name] = "1"
sys.path[:0] = [
    str(ROOT / name) for name in ("outage", "sumfork", "exposure", "stack_samples")
]
import numpy
import reference
import scipy
from integer import IntegerPlanner

import exposure
import outage
import stack_samples
import sumfork


def paired(rounds, engines):
    expected = None
    samples = {name: [] for name in engines}
    orders = list(permutations(engines))
    if rounds % len(orders):
        raise ValueError("unbalanced runner orders")
    for i in range(-1, rounds):
        for name in orders[i % len(orders)]:
            start = perf_counter_ns()
            result = engines[name]()
            elapsed = perf_counter_ns() - start
            if expected is None:
                expected = result
            elif result != expected:
                raise RuntimeError(f"{name} disagrees with the first result")
            if i >= 0:
                samples[name].append(elapsed)
    return {
        "samples_ns": samples,
        "median_ns": {k: median(v) for k, v in samples.items() if v},
    }, expected


def csv_trial(rounds):
    tables = [sumfork.analyze(data, spec) for data, spec in sheets()]
    report, plans = paired(
        rounds,
        {
            "pair_cover": lambda: [
                sumfork.distinguish(t["worlds"], t["questions"]) for t in tables
            ],
            "scipy_highs": lambda: [
                reference.questionnaire(t["worlds"], t["questions"]) for t in tables
            ],
        },
    )
    for table, plan in zip(tables, plans, strict=True):
        for world in table["worlds"]:
            answer = [world["answers"][i] for i in plan["chosen"]]
            if sumfork.resolve(table, answer)["sum"] != world["sum"]:
                raise RuntimeError("questionnaire misses a valid total")
    return report | {"plans": plans, "worlds": [len(t["worlds"]) for t in tables]}


def measure_outages(specs):
    result = []
    for s in specs:
        report = outage.solve(s)
        result.append(
            (
                report["by_longest_run"],
                report["minimum"]["possible_starts"],
                report["maximum"]["possible_starts"],
            )
        )
    return result


def outage_trial(rounds):
    specs, held = zip(*low_water(), strict=True)
    report, outcomes = paired(
        rounds,
        {
            "merged": lambda: measure_outages(specs),
            "numpy": lambda: [reference.water(s) for s in specs],
        },
    )
    counts = []
    for spec, observed, (hist, _, _) in zip(specs, held, outcomes, strict=True):
        duration = max(
            (
                len(list(g))
                for below, g in groupby(
                    observed,
                    lambda v, threshold=spec["offline_at_most"]: v <= threshold,
                )
                if below
            ),
            default=0,
        )
        if duration not in hist:
            raise RuntimeError("held-out run excluded")
        counts.append([sum(hist.values()), min(hist), max(hist), duration])
    return report | {"windows": counts}


def sweep(spec):
    return list(
        exposure.rank_candidates(
            spec["samples"], spec["candidates"], spec["slope"], spec["levels"]
        )
    )


def exposure_trial(rounds, kernel):
    specs, held = zip(*water_windows(), strict=True)
    report, outcomes = paired(
        rounds,
        {
            "cpp": lambda: [kernel(s) for s in specs],
            "sweep": lambda: [sweep(s) for s in specs],
            "numpy": lambda: [reference.exposure(s) for s in specs],
            "peaks": lambda: [reference.exposure(s, peaks_only=True) for s in specs],
        },
    )
    checks = []
    for spec, observed, rows in zip(specs, held, outcomes, strict=True):
        result = exposure.analyze(spec)
        best = max(rows, key=lambda r: r[-1])
        t = best[0]
        if t != result["recommended_time"] or any(
            not lo <= observed[x] <= hi for x, lo, hi, _, _ in rows
        ):
            raise RuntimeError("held-out reading or probe ranking mismatch")
        amended = sorted([*spec["samples"], [t, observed[t]]])
        refined = exposure.analyze(
            {
                k: v
                for k, v in (spec | {"samples": amended}).items()
                if k != "candidates"
            }
        )
        if refined["width"] > result["worst_remaining"]["width"]:
            raise RuntimeError("held-out reading exceeds worst bound")
        checks.append(
            [
                t,
                str(result["width"]),
                str(result["worst_remaining"]["width"]),
                str(refined["width"]),
            ]
        )
    return report | {"windows": checks, "candidates": sum(map(len, outcomes))}


def profile_trial(rounds):
    cases = {
        name: (stack_samples.timelines(s), s["available"], held)
        for name, s, held in profiles()
    }
    report, policies = paired(
        rounds,
        {
            "masks": lambda: [
                stack_samples.plan(paths, probes) for paths, probes, _ in cases.values()
            ],
            "tuple_groups": lambda: [
                reference.stack_policy(paths, probes)
                for paths, probes, _ in cases.values()
            ],
        },
    )
    summary = {}
    for (name, (paths, _, held)), plan in zip(cases.items(), policies, strict=True):
        if held not in paths:
            raise RuntimeError("held-out history excluded")
        for path in paths:
            node = plan["policy"]
            while "tick" in node:
                top = path[node["tick"]]
                node = next(b["then"] for b in node["branches"] if b["stack"] == top)
            if node["hot"] != stack_samples.winners(path):
                raise RuntimeError("wrong hot function")
        summary[name] = [len(paths), len(plan["fixed"]), plan["adaptive_depth"]]
    return report | {"operations": summary}


def check_kernel(kernel):
    rng = Random(311)
    for _ in range(240):
        t = -100
        speed = rng.randint(1, 200)
        height = rng.randint(-500, 500)
        points = [[t, height]]
        probes = []
        for _ in range(rng.randrange(1, 7)):
            width = rng.randrange(2, 10)
            probes.extend(range(t + 1, t + width))
            height += rng.randint(-width * speed, width * speed)
            t += width
            points.append([t, height])
        levels = [
            [rng.randint(-600, 600), rng.randint(1, 20)]
            for _ in range(rng.randrange(1, 17))
        ]
        spec = {
            "samples": points,
            "levels": levels,
            "candidates": probes,
            "slope": speed,
        }
        if kernel(spec) != sweep(spec):
            raise RuntimeError("integer rank disagrees with Python")
    extreme = {
        "samples": [[-(10**6), -(10**6)], [10**6, 10**6]],
        "levels": [[0, 10**5]] * 16,
        "candidates": [-1, 0, 1],
        "slope": 10**5,
    }
    if kernel(extreme) != sweep(extreme):
        raise RuntimeError("maximum-range rank mismatch")
    for override in [
        {"slope": 100001},
        {"candidates": [10**6]},
        {"candidates": [0, 0]},
        {"candidates": [10**80]},
        {"levels": [[0, False]]},
        {"levels": [[0, 0]]},
    ]:
        try:
            kernel(extreme | override)
        except ValueError:
            continue
        raise RuntimeError("invalid telemetry accepted")


def run(rounds):
    cxx = os.environ.get("CXX", "c++")
    with tempfile.TemporaryDirectory() as path:
        library = Path(path) / "integer.so"
        subprocess.run(
            [
                cxx,
                "-std=c++17",
                "-O3",
                "-fPIC",
                "-shared",
                "-Wall",
                "-Wextra",
                "-Werror",
                ROOT / "exposure/integer.cpp",
                "-o",
                library,
            ],
            check=True,
            timeout=60,
        )
        kernel = IntegerPlanner(library)
        check_kernel(kernel)
        return {
            "platform": platform.system(),
            "arch": platform.machine(),
            "python": platform.python_version(),
            "c++": subprocess.check_output([cxx, "--version"], text=True).splitlines()[
                0
            ],
            "scipy": scipy.__version__,
            "numpy": numpy.__version__,
            "station_sha256": DIGEST,
            "rounds": rounds,
            "sumfork": csv_trial(rounds),
            "exposure": exposure_trial(rounds, kernel),
            "stack_samples": profile_trial(rounds),
            "outage": outage_trial(rounds),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="check every method once without timing"
    )
    parser.add_argument("--rounds", type=int, choices=[24, 48], default=24)
    args = parser.parse_args()
    result = run(0 if args.check else args.rounds)
    if args.check:
        archived = json.loads(Path(__file__).with_name("macos-arm64.json").read_text())
        for experiment in ("exposure", "outage", "sumfork", "stack_samples"):
            for key, value in archived[experiment].items():
                if (
                    key not in ("median_ns", "samples_ns")
                    and result[experiment][key] != value
                ):
                    raise RuntimeError(f"archive drift in {experiment} {key}")
    print(json.dumps(result, indent=2))
