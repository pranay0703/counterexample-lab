"""Matched cold CLI comparison of the two general Go late-record solvers."""

import argparse
import json
import os
import platform
import subprocess
import tempfile
from math import factorial
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from cases import HERE, cases
from crossover import workload
from order_statistics import oracle, scenarios


def inputs():
    uneven, *_, wide = list(scenarios())[:29]
    return {
        "eight_triples": [spec for _, spec in cases()],
        "five_each": [workload(5)],
        "unequal": [uneven],
        "sixty_four_actions": [wide],
        "early_windows": [
            wide | {"ends": [3600, 7200, 10800, 21600, 43200, 64800, 86400]}
        ],
    }


def compare(engine, folder, batch, rounds, *, shared=False):
    files = []
    for i, spec in enumerate(batch):
        path = folder / f"{i}.json"
        path.write_text(json.dumps(spec))
        files.append(path)
    commands = [files] if shared else [[path] for path in files]
    samples = {"marginals": [], "losses": []}
    env = os.environ | {"GOMAXPROCS": "1"}
    reference = None
    for i in range(rounds + 1):
        for mode in list(samples)[:: 1 if i % 2 == 0 else -1]:
            start = perf_counter_ns()
            raw = [
                subprocess.check_output(
                    [engine, "--" + mode, *paths], env=env, timeout=30
                )
                for paths in commands
            ]
            elapsed = perf_counter_ns() - start
            reports = (
                json.loads(raw[0])
                if shared and len(files) > 1
                else list(map(json.loads, raw))
            )
            if mode == "marginals" and any(r.get("method") != "split" for r in reports):
                raise ValueError("unexpected fallback")
            values = [(r["schedules"], r["dropped_orders"]) for r in reports]
            if reference is None:
                reference = values
            if reference != values:
                raise ValueError("different record counts")
            if i:
                samples[mode].append(elapsed)
    if reference != [oracle(spec) for spec in batch]:
        raise ValueError("independent order-statistic check failed")
    for (total, _), spec in zip(reference, batch, strict=True):
        chain_sizes = list(map(len, spec["producers"].values()))
        exact = factorial(sum(chain_sizes))
        for n in chain_sizes:
            exact //= factorial(n)
        if exact != total:
            raise ValueError("wrong multinomial count")
    return {
        "records": sum(len(d) for _, d in reference),
        "at_risk": sum(n > 0 for _, d in reference for n in d.values()),
        "schedules": sum(n for n, _ in reference),
        "ns": samples,
        "median_ns": {k: median(v) for k, v in samples.items() if v},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        engine = folder / "window-count"
        subprocess.run(
            ["go", "build", "-trimpath", "-o", engine, "."],
            cwd=HERE.parent / "engine",
            env=os.environ
            | {
                "GOMAXPROCS": "1",
                "GOWORK": "off",
                "GOTOOLCHAIN": "local",
                "GOPROXY": "off",
                "GOFLAGS": "-p=1",
            },
            timeout=120,
            check=True,
        )
        results = {
            k: compare(engine, folder, v, 0 if args.check else 16)
            for k, v in inputs().items()
        }
        results["one_launch"] = compare(
            engine,
            folder,
            inputs()["eight_triples"],
            0 if args.check else 16,
            shared=True,
        )
    print(
        json.dumps(
            {
                "go": subprocess.check_output(["go", "version"], text=True).strip(),
                "arch": platform.machine(),
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
