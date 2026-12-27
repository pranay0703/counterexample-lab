"""Compare late-record multiplicities, rejecting any mismatch before reporting timings."""

import argparse
import itertools
import json
import math
import os
import platform
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from cases import HERE, cases


def encoded(spec, records=3, *, limit=5):
    if set(spec) != {"ends", "producers"} or not 1 <= records <= limit:
        raise ValueError("comparison requires three independent bounded chains")
    ends = spec["ends"]
    if (
        not ends
        or list(ends) != sorted(set(ends))
        or any(type(x) is not int or not 0 < x < 2**31 for x in ends)
    ):
        raise ValueError("require increasing positive signed 32-bit window ends")
    rows = []
    ids = []
    for actions in spec["producers"].values():
        if len(actions) != records + 1 or [a[1] for a in actions] != [
            "data",
            "mark",
        ] + ["data"] * (len(actions) - 2):
            raise ValueError("expected a single mark after the first data record")
        if any(
            type(a[2]) is not int
            or not 0 <= a[2] <= ends[-1]
            or (a[1] == "data" and a[2] == ends[-1])
            for a in actions
        ):
            raise ValueError("out-of-range event time")
        if actions[1][2] not in [0, *spec["ends"]]:
            raise ValueError("mark must align with a window boundary")
        row = []
        for a in actions:
            if a[1] == "data":
                ids.append(a[0])
                row.append(next(end for end in spec["ends"] if end > a[2]))
            else:
                row.append(a[2])
        rows.append(" ".join(map(str, row)))
    if len(rows) != 3:
        raise ValueError("expected three producers")
    return "\n".join(rows).encode(), ids


def via_dag(nx, spec):
    graph = nx.DiGraph()
    markers = set()
    frontier = spec["ends"][-1]
    counts = {}
    for actions in spec["producers"].values():
        graph.add_edges_from(itertools.pairwise(a[0] for a in actions))
        for event in actions:
            if event[1] == "mark":
                markers.add(event[0])
                frontier = min(frontier, event[2])
            else:
                counts[event[0]] = 0
    late = {
        a[0]
        for actions in spec["producers"].values()
        for a in actions
        if a[1] == "data" and a[2] < frontier
    }
    total = 0
    for order in nx.all_topological_sorts(graph):
        total += 1
        for name in reversed(order):
            if name in markers:
                break
            if name in late:
                counts[name] += 1
    return total, counts


def benchmark(go, cpp, nx, repeats, folder):
    entries = []
    for key, spec in cases():
        path = folder / (key + ".json")
        path.write_text(json.dumps(spec))
        data, ids = encoded(spec)
        entries.append((key, path, spec, data, ids))

    def native_go():
        for key, path, _, __, ___ in entries:
            report = json.loads(
                subprocess.check_output(
                    [go, "--losses", path],
                    env={**os.environ, "GOMAXPROCS": "1"},
                    timeout=10,
                )
            )
            yield key, (report["schedules"], report["dropped_orders"])

    def native_cpp():
        for key, _, __, data, ids in entries:
            numbers = list(
                map(int, subprocess.check_output([cpp], input=data, timeout=10).split())
            )
            yield key, (numbers[0], dict(zip(ids, numbers[1:], strict=True)))

    def networkx():
        for key, _, spec, __, ___ in entries:
            yield key, via_dag(nx, spec)

    runners = {"go": native_go, "cpp": native_cpp, "networkx": networkx}
    samples = {name: [] for name in runners}
    reference = None
    for i in range(repeats + 1):
        # Rotate the first runner after an unmeasured warmup.
        order = list(runners)
        offset = i % len(order)
        for name in order[offset:] + order[:offset]:
            start = time.perf_counter_ns()
            results = dict(runners[name]())
            elapsed = time.perf_counter_ns() - start
            if reference is None:
                reference = results
            if results != reference:
                raise ValueError(f"{name} disagrees with a prior run")
            if i:
                samples[name].append(elapsed)
    if not reference or any(
        n != math.factorial(12) // math.factorial(4) ** 3 for n, _ in reference.values()
    ):
        raise ValueError("count failed multinomial check")
    return {
        "samples_ns": samples,
        "median_ns": {
            name: statistics.median(times) for name, times in samples.items()
        },
        "cases": {
            key: {"orders": n, "dropped_orders": lost}
            for key, (n, lost) in reference.items()
        },
    }


def main():
    import networkx as nx

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, choices=[3, 6, 9], default=3)
    args = parser.parse_args()
    cxx = os.environ.get("CXX", "c++")
    versions = {
        "os": platform.system(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "networkx": nx.__version__,
        "c++": subprocess.check_output([cxx, "--version"], text=True).splitlines()[0],
        "go": subprocess.check_output(["go", "version"], text=True).strip(),
    }
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        cpp, go = path / "permutations", path / "window-count"
        subprocess.run(
            [cxx, "-O3", "-std=c++17", HERE / "permutations.cpp", "-o", cpp], check=True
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
                    "versions": versions,
                    "repeats": args.repeats,
                    **benchmark(go, cpp, nx, args.repeats, path),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
