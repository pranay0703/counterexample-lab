"""Compare fresh process costs at five trace lengths on one fixed USGS triple."""

import json
import math
import os
import platform
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from cases import HERE, WINDOW, traces
from compare import encoded


def workload(n):
    records = traces(records=n)
    return {
        "ends": list(range(WINDOW, 86401, WINDOW)),
        "producers": {k: records[k] for k in ("ak", "ci", "hv")},
    }


def measure(folder, go, cpp, n, repeats):
    spec = workload(n)
    path = folder / "case.json"
    path.write_text(json.dumps(spec))
    data, ids = encoded(spec, records=n)
    env = {**os.environ, "GOMAXPROCS": "1"}
    runs = {"go": ([go, "--losses", path], None), "cpp": ([cpp, str(n)], data)}
    samples = {k: [] for k in runs}
    expected = None
    for i in range(repeats + 1):
        for engine in runs if i % 2 == 0 else reversed(runs):
            command, payload = runs[engine]
            start = time.perf_counter_ns()
            raw = subprocess.check_output(command, env=env, input=payload, timeout=20)
            elapsed = time.perf_counter_ns() - start
            if engine == "go":
                report = json.loads(raw)
                observed = report["schedules"], report["dropped_orders"]
            else:
                count, *counters = map(int, raw.split())
                observed = count, dict(zip(ids, counters, strict=True))
            if expected is None:
                expected = observed
            if (
                expected != observed
                or observed[0]
                != math.factorial(3 * (n + 1)) // math.factorial(n + 1) ** 3
            ):
                raise RuntimeError("different schedule count or marginals")
            if i:
                samples[engine].append(elapsed)
    return {
        "records_each": n,
        "schedules": expected[0],
        "dropped_orders": expected[1],
        "states": report["states"],
        "samples_ns": samples,
        "median_ns": {
            name: statistics.median(times) for name, times in samples.items()
        },
    }


def main():
    cxx = os.environ.get("CXX", "c++")
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        go = folder / "window-count"
        cpp = folder / "permutations"
        subprocess.run(
            [cxx, "-std=c++17", "-O3", HERE / "permutations.cpp", "-o", cpp], check=True
        )
        subprocess.run(
            ["go", "build", "-trimpath", "-o", go, "."],
            cwd=HERE.parent / "engine",
            check=True,
            env={
                **os.environ,
                "GOPROXY": "off",
                "GOMAXPROCS": "1",
                "GOTOOLCHAIN": "local",
                "GOFLAGS": "-p=1",
                "GOWORK": "off",
            },
        )
        print(
            json.dumps(
                {
                    "versions": {
                        "os": platform.system(),
                        "arch": platform.machine(),
                        "python": platform.python_version(),
                        "c++": subprocess.check_output(
                            [cxx, "--version"], text=True
                        ).splitlines()[0],
                        "go": subprocess.check_output(
                            ["go", "version"], text=True
                        ).strip(),
                    },
                    "repeats": 4,
                    "sweep": [measure(folder, go, cpp, n, 4) for n in range(1, 6)],
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
