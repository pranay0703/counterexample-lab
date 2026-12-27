"""Run the seventeen additional comparisons, serially, without speed gates."""

import argparse
import sys

from public_workloads import exercise

SUITES = {
    "storage": (("run", "--check", "--check-git"),),
    "timing": (("compare", "--rounds", "0"), ("sensitivity",)),
    "signals": (("run", "--check"),),
    "releases": (
        ("withdrawals", "--repeats", "6"),
        ("flow_batch", "--rounds", "24"),
        ("price_vector",),
        ("pins", "--repeats", "2"),
        ("packets", "--repeats", "2"),
        ("budgets",),
        ("provision",),
        ("preprocess", "--repeats", "2"),
    ),
}


def verify(suites):
    for suite in suites:
        for name, *options in SUITES[suite]:
            program = f"benchmarks/{suite}/{name}.py"
            print(sys.executable, program, *options, flush=True)
            # Drivers compare complete reports or defined projections within
            # each run. Several also compare the archived workload answers.
            if not exercise(program, *options):
                raise RuntimeError(f"empty benchmark report from {program}")
    print("All selected comparisons passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", action="append", choices=SUITES)
    verify(parser.parse_args().suite or SUITES)
