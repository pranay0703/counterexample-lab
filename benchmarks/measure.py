"""Time complete CLI calls and report work counters on fixed stress inputs."""

import argparse
import json
import math
import platform
import subprocess
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from toolchain import CXX, ENV, FLAGS, GO, PYTHON, ROOT, build


def output(*command):
    return subprocess.check_output(command, cwd=ROOT, env=ENV, timeout=120)


def timed(command):
    start = perf_counter_ns()
    data = output(*command)
    elapsed = perf_counter_ns() - start
    return elapsed, json.loads(data)


def equivalence(report):
    """Exclude tie-dependent example paths and compare the actual optimization targets."""
    plan = report["plan"]
    return {
        "schedules": report["schedules"],
        "lossless": report["lossless"],
        "distribution": [
            [item["witness"]["totals"], item["count"]] for item in report["outputs"]
        ],
        "bounds": [
            [row["end"], row["min"]["totals"][i], row["max"]["totals"][i]]
            for i, row in enumerate(report["bounds"])
        ],
        "plan": {
            k: plan[k] for k in ("status", "plans", "selected", "cost", "schedules")
        },
    }


def summary(samples):
    return {
        "samples_ns": samples,
        "median_ns": median(samples),
        "min_ns": min(samples),
        "max_ns": max(samples),
    }


def compare(commands, repeats, project):
    commands = list(commands.items())
    samples = {key: [] for key, _ in commands}
    expected = None
    # The first pair warms the filesystem and interpreter bytecode caches.
    for i in range(repeats + 1):
        for name, cmd in commands if i % 2 == 0 else reversed(commands):
            elapsed, result = timed(cmd)
            view = json.dumps(project(result), sort_keys=True, allow_nan=False)
            if expected is None:
                expected = view
            if view != expected:
                raise RuntimeError(f"mismatched result for {name} on round {i}")
            if i:
                samples[name].append(elapsed)
    baseline, alternative = samples.values()
    return {
        "calls": {name: summary(times) for name, times in samples.items()},
        "baseline_over_alternative": round(median(baseline) / median(alternative), 2),
    }


def coverage(schedule, tree):
    _, delivery = timed([schedule, GO / "stress.json"])
    _, sums = timed(
        [PYTHON, "roundpanel/native.py", "--engine", tree, "roundpanel/stress.json"]
    )
    _, monitor = timed(
        [PYTHON, "scrapetwins/scrapetwins.py", "--stats", "scrapetwins/stress.json"]
    )
    expected = math.factorial(48) // math.factorial(12) ** 4
    if delivery["schedules"] != expected or delivery["lossless"] * 4 != expected:
        raise RuntimeError("invalid stress schedule counts")
    if sums["compatible_count"] != 442367799377597853 or sums["witness"] is None:
        raise RuntimeError("unexpected 37-leaf count")
    if monitor["histories"] != 5**48 or len(monitor["frontier"]) != 1:
        raise RuntimeError("unexpected monitoring frontier")
    return {
        "watermarks": {
            "orders": delivery["schedules"],
            "lossless": delivery["lossless"],
            "outcomes": len(delivery["outputs"]),
            **delivery["stats"],
        },
        "roundpanel": {k: v for k, v in sums.items() if k != "witness"},
        "scrapetwins": {"histories": monitor["histories"], **monitor["stats"]},
    }


def measure(folder, repeats):
    schedule, tree = build(folder)
    environment = {
        "os": platform.system(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "go": output("go", "version").decode().strip(),
        "compiler": output(CXX, "--version").decode().splitlines()[0],
        "flags": FLAGS,
        "GOMAXPROCS": ENV["GOMAXPROCS"],
    }
    scrape = [
        PYTHON,
        "scrapetwins/scrapetwins.py",
        "scrapetwins/medium.json",
        "--engine",
    ]
    medium = GO / "medium.json"
    return {
        "environment": environment,
        "repeats": repeats,
        "scrapetwins": compare(
            {
                "python_enumerate": [*scrape, "exhaustive"],
                "python_blocks": [*scrape, "blocks"],
            },
            repeats,
            lambda result: result,
        ),
        "watermarks": compare(
            {
                "python_enumerate": [PYTHON, "watermarks/watermarks.py", medium],
                "go_prefixes": [schedule, medium],
            },
            repeats,
            equivalence,
        ),
        "coverage": coverage(schedule, tree),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repeats", type=int, default=8, help="even number of paired trials, 2..20"
    )
    repeats = parser.parse_args().repeats
    if repeats not in range(2, 21, 2):
        parser.error("choose an even number of trials in 2..20")
    with TemporaryDirectory() as folder:
        print(json.dumps(measure(Path(folder), repeats), indent=2))
