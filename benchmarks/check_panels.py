"""Audit minimum annual panels using scalar evaluation and an integer program."""

import csv
import json
import math
import sys
import warnings
from functools import cache
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

FIELD = Path(__file__).resolve().parents[1] / "roundpanel" / "field"


def scalar_trees(row):
    """Enumerate scalar results in a consistent order unrelated to reported tree IDs."""

    @cache
    def visit(values):
        if len(values) == 1:
            return values
        return tuple(
            a + b
            for split in reversed(range(1, len(values)))
            for b in visit(values[split:])
            for a in visit(values[:split])
        )

    try:
        return visit(tuple(row))
    finally:
        visit.cache_clear()


def prove_size(disagree, claimed):
    # Keep every distinct nonzero column, even dominated constraints.
    rows = np.unique(disagree[:, disagree.any(axis=0)].T, axis=0)
    n = disagree.shape[0]
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="Unrecognized options detected.*threads",
            category=RuntimeWarning,
        )
        solution = milp(
            np.ones(n),
            integrality=1,
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(rows, 1, np.inf),
            options={"threads": 1, "time_limit": 30.0, "mip_rel_gap": 0.0},
        )
    if (
        not solution.success
        or solution.mip_gap != 0
        or not math.isclose(solution.fun, claimed, abs_tol=1e-7)
        or not np.all(rows @ np.rint(solution.x) >= 1)
    ):
        raise ValueError(f"failed to certify {claimed} years: {solution.message}")


def audit(reports):
    data = json.loads((FIELD / "macos-arm64.json").read_text())
    with (FIELD / "mauna_loa.csv").open(encoding="utf-8") as source:
        reader = csv.reader(source)
        next(reader)
        years = {int(year): scalar_trees(map(float, cells)) for year, *cells in reader}
    if reports.keys() != data["outputs_hex"].keys():
        raise ValueError("archived reducers differ")
    # Row-wise Python loops avoid sharing tree construction or bit packing
    # with the production code. All inputs and all intermediate sums are positive.
    results = np.asarray(list(years.values()))
    expected = {
        "numpy.sum": (15, 7, 12),
        "math.fsum": (8, 2, 7),
        "python.sum": (8, 2, 7),
        "torch.sum": (4, 13, 2),
    }
    for name, report in reports.items():
        targets = np.array(list(map(float.fromhex, data["outputs_hex"][name])))
        mismatch = results != targets[:, None]
        excluded = mismatch.any(axis=0)
        solutions = report["minimum_subsets"]
        score = len(report["years"]), len(solutions), len(report["mandatory"])
        if (
            score != expected[name]
            or int((~excluded).sum()) != report["surviving_trees"]
        ):
            raise ValueError(f"{name}: published summary changed")
        prove_size(mismatch, score[0])
        if (
            solutions != sorted(set_as_lists(solutions))
            or report["years"] != solutions[0]
        ):
            raise ValueError(f"{name}: inconsistent solution order")
        common = set.intersection(*map(set, solutions))
        if sorted(common) != report["mandatory"]:
            raise ValueError(f"{name}: wrong mandatory years")
        for choice in solutions:
            if choice != sorted(set(choice)) or len(choice) != score[0]:
                raise ValueError(f"{name}: invalid year selection")
            reduced = mismatch[[list(years).index(year) for year in choice]]
            if not np.array_equal(reduced.any(axis=0), excluded):
                raise ValueError(f"{name}: a survivor changed")
        witnesses = report["drop_witnesses"]
        for year, witness in zip(solutions[0], witnesses, strict=True):
            keep = [list(years).index(y) for y in solutions[0] if y != year]
            extra = int((excluded & ~mismatch[keep].any(axis=0)).sum())
            if witness["omit"] != year or extra != witness["extra_trees"] or extra == 0:
                raise ValueError(f"{name}: incorrect necessity count")


def set_as_lists(choices):
    return [list(c) for c in set(map(tuple, choices))]


if __name__ == "__main__":
    audit(json.load(sys.stdin))
    print(
        "HiGHS confirms all four minimum panel sizes. Scalar replay agrees on every submitted subset."
    )
