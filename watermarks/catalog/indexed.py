"""Measure all three one-mark kernels with equal in-memory inputs and outputs."""

import argparse
import json
import os
import platform
import random
import subprocess
import tempfile
from itertools import combinations
from pathlib import Path
from statistics import median

from cases import HERE, WINDOW, traces
from compare import encoded
from order_statistics import oracle
from race import inputs, payload

METHODS = ("indexed", "losses", "positive")


def sweep():
    """Include every available common prefix and every triple at both resolutions."""
    batch = []
    for step in (WINDOW, 3600):
        for rows in range(1, 14):
            streams = traces(records=rows)
            for chain in streams.values():
                chain[1][2] = chain[0][2] // step * step
            for trio in combinations(streams, 3):
                batch.append(
                    {
                        "ends": list(range(step, 86401, step)),
                        "producers": {k: streams[k] for k in trio},
                    }
                )
    random.Random(20250101).shuffle(batch)
    return batch


def measure(engine, batch, check):
    data = payload(batch)
    expected = []
    for spec in batch:
        n = len(next(iter(spec["producers"].values()))) - 1
        _, ids = encoded(spec, n, limit=13)
        schedules, lost = oracle(spec)
        expected.append([schedules, *(lost[key] for key in ids)])
    for method in METHODS:
        report = subprocess.check_output([engine, method], input=data, timeout=15)
        if [list(map(int, row.split())) for row in report.splitlines()] != expected:
            raise ValueError(f"order statistics disagree with {method}")
    facts = {
        "cases": len(batch),
        "records": sum(len(row) - 1 for row in expected),
        "at_risk": sum(x > 0 for row in expected for x in row[1:]),
    }
    if check:
        return facts
    raw = subprocess.check_output([engine, "indexed-time"], input=data, timeout=30)
    trials = [list(map(int, row.split())) for row in raw.splitlines()]
    if len(trials) != 24 or any(
        len(row) != 4 or row[0] != 500000 // len(batch) for row in trials
    ):
        raise ValueError("unexpected trial shape")
    loops = trials[0][0]
    samples = {
        method: [row[i] for row in trials] for i, method in enumerate(METHODS, 1)
    }
    return {
        **facts,
        "batches": loops,
        "ns": samples,
        "median_ns_per_batch": {k: median(v) / loops for k, v in samples.items()},
    }


def run(check):
    compiler = os.environ.get("CXX", "c++")
    flags = ["-O3", "-std=c++17", "-Wall", "-Wextra", "-Wpedantic"]
    with tempfile.TemporaryDirectory() as temp:
        exe = Path(temp) / "indexed"
        subprocess.run(
            [compiler, *flags, HERE / "race.cpp", "-o", exe], check=True, timeout=60
        )
        jobs = [*inputs(), *inputs(hourly=True), ("sweep", sweep())]
        results = {name: measure(exe, batch, check) for name, batch in jobs}
    if check:
        stored = json.loads((HERE / "indexed-arm64.json").read_text())["workloads"]
        if results.keys() != stored.keys():
            raise ValueError("workload list changed")
        for name, facts in results.items():
            entry = stored[name]
            if any(entry[k] != v for k, v in facts.items()):
                raise ValueError(f"workload changed for {name}")
            for k in METHODS:
                samples = entry["ns"][k]
                if (
                    len(samples) != 24
                    or median(samples) / entry["batches"]
                    != entry["median_ns_per_batch"][k]
                ):
                    raise ValueError(f"invalid archived timing for {name}")
    return {
        "compiler": subprocess.check_output(
            [compiler, "--version"], text=True
        ).splitlines()[0],
        "flags": flags,
        "arch": platform.machine(),
        "workloads": results,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    print(json.dumps(run(p.parse_args().check), indent=2))
