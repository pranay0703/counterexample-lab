"""Compare positive and complementary event counts on matched native kernels."""

import argparse
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from cases import HERE, WINDOW, cases, traces
from compare import encoded
from crossover import workload


def inputs(*, hourly=False):
    if hourly:
        producer = traces(records=12)
        for events in producer.values():
            events[1][2] = events[0][2] // 3600 * 3600
        yield (
            "hourly/12",
            [{"producers": producer, "ends": list(range(3600, 86401, 3600))}],
        )
        return
    yield "original", [spec for _, spec in cases()]
    for n in range(1, 6):
        yield f"ak-ci-hv/{n}", [workload(n)]
    # These are the only three networks in the frozen data with 12 rows.
    producers = traces(records=12)
    if set(producers) != {"ak", "ci", "us"}:
        raise ValueError("expected the three longest independent chains")
    yield (
        "ak-ci-us/12",
        [{"producers": producers, "ends": list(range(WINDOW, 86401, WINDOW))}],
    )


def payload(batch):
    result = str(len(batch)) + "\n"
    for spec in batch:
        rows = len(next(iter(spec["producers"].values()))) - 1
        raw, _ = encoded(spec, records=rows, limit=13)
        result += f"{rows}\n{raw.decode()}\n"
    return result.encode()


def run_case(exe, batch, check_only):
    data = payload(batch)
    samples = {"losses": [], "positive": []}
    expected = None
    for i in range(1 if check_only else 17):
        for name in list(samples)[:: 1 if i % 2 == 0 else -1]:
            start = perf_counter_ns()
            result = subprocess.check_output([exe, name], input=data, timeout=15)
            elapsed = perf_counter_ns() - start
            if expected is not None and expected != result:
                raise RuntimeError("native methods disagree")
            expected = result
            if i:
                samples[name].append(elapsed)
    record = {
        "counts": [list(map(int, line.split())) for line in expected.splitlines()]
    }
    if check_only:
        return record
    rows = subprocess.check_output([exe, "time"], input=data, timeout=30).splitlines()
    loops, fast, control = zip(*(map(int, r.split()) for r in rows), strict=True)
    if len(set(loops)) != 1 or len(rows) != 16:
        raise RuntimeError("unbalanced trials")
    for field, times, repeat in [
        ("cold", samples, 1),
        ("resident", {"losses": fast, "positive": control}, loops[0]),
    ]:
        record[field] = {
            "batches": repeat,
            "ns": times,
            "median_ns_per_batch": {k: median(v) / repeat for k, v in times.items()},
        }
    return record


def check_positions(exe):
    """Expose every possible late position, including the uint64 boundary."""
    from math import factorial

    data = ["13"]
    expected = []
    for rows in range(1, 14):
        n = rows + 1
        data.append(str(rows))
        data.extend(["100 50" + " 50" * (rows - 1)] * 3)
        expected.append(factorial(n * 3) // factorial(n) ** 3)
    output = []
    for mode in ("positive", "losses", "indexed"):
        raw = subprocess.check_output(
            [exe, mode], input="\n".join(data).encode(), timeout=15
        )
        output.append([list(map(int, line.split())) for line in raw.splitlines()])
    if (
        not output[0] == output[1] == output[2]
        or [row[0] for row in output[0]] != expected
    ):
        raise RuntimeError("counts differ at a supported chain length")


def benchmark(check_only, *, hourly=False):
    compiler = os.environ.get("CXX", "c++")
    flags = ["-O3", "-std=c++17", "-Wall", "-Wextra", "-Wpedantic"]
    with tempfile.TemporaryDirectory() as temp:
        exe = Path(temp) / "race"
        subprocess.run(
            [compiler, *flags, HERE / "race.cpp", "-o", exe], check=True, timeout=45
        )
        reports = {
            name: run_case(exe, specs, check_only)
            for name, specs in inputs(hourly=hourly)
        }
        if check_only:
            check_positions(exe)
            archive = json.loads(
                (
                    HERE / ("hourly-arm64.json" if hourly else "race-arm64.json")
                ).read_text()
            )
            if any(
                r["counts"] != archive["workloads"][k]["counts"]
                for k, r in reports.items()
            ):
                raise RuntimeError("native result differs from frozen observations")
        return {
            "compiler": subprocess.check_output(
                [compiler, "--version"], text=True
            ).splitlines()[0],
            "flags": flags,
            "system": [
                platform.system(),
                platform.machine(),
                platform.python_version(),
            ],
            "workloads": reports,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--hourly", action="store_true")
    args = p.parse_args()
    print(json.dumps(benchmark(args.check, hourly=args.hourly), indent=2))
