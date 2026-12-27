"""Reproduce five bounded storage workloads, serially and with matched answers."""

import argparse
import json
import platform
import sqlite3
import sys
from importlib.metadata import version
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJECTS = ("cutledger", "query_rehearsal", "rollword", "save_recovery", "suffixstate")
sys.path[:0] = [str(ROOT / p) for p in PROJECTS]

import catalog  # noqa: E402
import metapages  # noqa: E402
import newlines  # noqa: E402
import revisions  # noqa: E402

CASES = dict(
    zip(
        PROJECTS,
        (
            revisions.prepare,
            catalog.prepare_queries,
            catalog.prepare_rollout,
            metapages.prepare,
            newlines.prepare,
        ),
        strict=True,
    )
)


def measure(setup, rounds):
    runners, facts = setup()
    orders = list(permutations(runners))
    if rounds % len(orders):
        raise ValueError("need complete cycles of runner orders")
    reference = None
    samples = {name: [] for name in runners}
    for i in range(-1, rounds):
        for name in orders[i % len(orders)]:
            start = perf_counter_ns()
            result = runners[name]()
            elapsed = perf_counter_ns() - start
            if reference is None:
                reference = result
            if result != reference:
                raise RuntimeError(
                    f"answer mismatch in {name} during {setup.__module__}"
                )
            if i >= 0:
                samples[name].append(elapsed)
    return {
        "inputs": facts,
        "rounds": rounds,
        "ns": samples,
        "median_ns": {name: median(v) for name, v in samples.items()} if rounds else {},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--check", action="store_true", help="recompute answers once without timings"
    )
    p.add_argument(
        "--check-git",
        action="store_true",
        help="also re-extract the index from full Git history",
    )
    p.add_argument("--only", choices=CASES)
    args = p.parse_args()
    if args.check_git and revisions.ARCHIVE.read_text() != revisions.extract():
        raise ValueError("Git history projection drifted")
    results = {}
    for name, setup in CASES.items():
        if args.only and name != args.only:
            continue
        results[name] = measure(
            setup, 0 if args.check else (6 if name == "query_rehearsal" else 12)
        )
        print(name, results[name]["median_ns"], file=sys.stderr, flush=True)
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "arch": platform.machine(),
                "os": platform.system(),
                "sqlite": sqlite3.sqlite_version,
                "packages": {n: version(n) for n in ["automata-lib", "lmdb", "numpy"]},
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
