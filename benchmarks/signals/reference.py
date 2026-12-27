"""Independent baselines for the four frozen signal projections."""

import warnings
from functools import cache
from itertools import combinations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp


def questionnaire(worlds, questions):
    """One indicator per question, with a separation row per conflicting pair."""
    width = len(questions)
    rows = [
        [x != y for x, y in zip(a["answers"], b["answers"], strict=True)]
        for a, b in combinations(worlds, 2)
        if a["sum"] != b["sum"]
    ]
    # A one-unit cost improvement outweighs every cardinality or tie change.
    # At equal cost and size, favor earlier questions by their binary rank.
    base = 1 << width
    objective = [
        (q["cost"] * (width + 1) + 1) * base - (1 << (width - 1 - i))
        for i, q in enumerate(questions)
    ]
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="Unrecognized options detected.*threads",
            category=RuntimeWarning,
        )
        result = milp(
            objective,
            integrality=1,
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(np.unique(rows, axis=0), 1, np.inf),
            options={"threads": 1, "time_limit": 10.0, "mip_rel_gap": 0.0},
        )
    if (
        not result.success
        or result.mip_gap != 0
        or not np.allclose(result.x, np.rint(result.x), rtol=0, atol=1e-6)
    ):
        raise RuntimeError("HiGHS did not prove optimality")
    ids = np.flatnonzero(np.rint(result.x)).tolist()
    if not all(any(row[i] for i in ids) for row in rows):
        raise RuntimeError("incomplete cover")
    return {
        "chosen": ids,
        "cost": sum(questions[i]["cost"] for i in ids),
        "different_sum_pairs": len(rows),
        "status": "ask",
    }


def water(spec):
    """Enumerate all admissible discrete readings as a matrix of prefixes."""
    n = spec["ticks"]
    size = spec["ceiling"] + 1
    step = spec["max_change"]
    paths = np.arange(size, dtype=np.int16)[:, None]
    for i in range(1, n + 1):
        if i > 1:
            values = paths[:, -1, None] + np.arange(-step, step + 1, dtype=np.int16)
            row, col = np.nonzero((values >= 0) & (values < size))
            paths = np.column_stack((paths[row], values[row, col]))
        for a, b, target in spec["means"]:
            if b == i:
                # Half-up rounding using quotient and remainder.
                sums = paths[:, a:b].sum(axis=1)
                paths = paths[(2 * sums + b - a) // (2 * (b - a)) == target]
    depressed = paths <= spec["offline_at_most"]
    positions = np.arange(1, n + 1, dtype=np.int16)
    runs = positions - np.maximum.accumulate(np.where(depressed, 0, positions), axis=1)
    longest = runs.max(axis=1)
    values, counts = np.unique(longest, return_counts=True)

    def starts(length):
        if not length:
            return []
        right = np.flatnonzero((runs[longest == length] == length).any(axis=0))
        return (right + 1 - length).tolist()

    return (
        dict(zip(values.tolist(), counts.tolist(), strict=True)),
        starts(values[0]),
        starts(values[-1]),
    )


def exposure(spec, *, peaks_only=False):
    """Evaluate all possible corners on this integer telemetry lattice."""
    anchors = np.asarray(spec["samples"], dtype=np.int64)
    x = np.asarray(spec["candidates"], dtype=np.int64)
    z, w = np.asarray(spec["levels"], dtype=np.int64).T
    speed = spec["slope"]
    right = np.searchsorted(anchors[:, 0], x)
    t, a = anchors[right - 1].T
    u, b = anchors[right].T
    low = np.maximum(a - speed * (x - t), b - speed * (u - x))
    high = np.minimum(a + speed * (x - t), b + speed * (u - x))
    # The partial tents of nonpositive radius contribute nothing. Evaluate
    # all shoulders and peaks plus legal endpoints, avoiding a dense grid.
    left_radius = speed * (x - t)[:, None] - np.abs(a[:, None] - z)
    right_radius = speed * (u - x)[:, None] - np.abs(b[:, None] - z)
    candidates = [low, high, np.broadcast_to(z, left_radius.shape)]
    if not peaks_only:
        candidates.extend(
            [z - left_radius, z + left_radius, z - right_radius, z + right_radius]
        )
    y = np.column_stack(candidates)
    y = np.clip(y, low[:, None], high[:, None])
    distance = np.abs(y[:, :, None] - z)
    scores = (
        np.maximum(0, left_radius[:, None, :] - distance)
        + np.maximum(0, right_radius[:, None, :] - distance)
    ) @ w
    maximum = scores.max(axis=1)
    reply = np.where(scores == maximum[:, None], y, low[:, None]).max(axis=1)
    initial = (
        np.maximum(
            0,
            speed * (u - t)[:, None] - np.abs(a[:, None] - z) - np.abs(b[:, None] - z),
        )
        @ w
    )
    return list(
        zip(
            x.tolist(),
            low.tolist(),
            high.tolist(),
            reply.tolist(),
            (initial - maximum).tolist(),
            strict=True,
        )
    )


def stack_policy(paths, probes):
    """Partition the surviving tuple IDs directly, including all fixed subsets."""
    labels = []
    for path in paths:
        tops = [stack[-1] for stack in path]
        counts = {s: tops.count(s) for s in set(tops)}
        high = max(counts.values())
        labels.append(tuple(sorted(k for k, v in counts.items() if v == high)))

    def valid(schedule):
        table = {}
        for i, path in enumerate(paths):
            observed = tuple(path[t] for t in schedule)
            if table.setdefault(observed, labels[i]) != labels[i]:
                return False
        return True

    fixed = next(
        selection
        for n in range(len(probes) + 1)
        for selection in combinations(probes, n)
        if valid(selection)
    )

    def split(ids, t):
        children = {}
        for i in ids:
            children.setdefault(paths[i][t], []).append(i)
        return children

    @cache
    def best(ids):
        if len({labels[i] for i in ids}) == 1:
            return 0, None
        minimum = len(probes) + 1, None
        for t in probes:
            groups = split(ids, t)
            if len(groups) > 1:
                worst = 0
                for child in groups.values():
                    worst = max(worst, 1 + best(tuple(child))[0])
                    if worst >= minimum[0]:
                        break
                if worst < minimum[0]:
                    minimum = worst, t
        return minimum

    def policy(ids):
        _, tick = best(ids)
        if tick is None:
            return {"hot": labels[ids[0]]}
        return {
            "tick": tick,
            "branches": [
                {"stack": s, "then": policy(tuple(group))}
                for s, group in sorted(split(ids, tick).items())
            ],
        }

    root = tuple(range(len(paths)))
    result = {"fixed": fixed, "adaptive_depth": best(root)[0], "policy": policy(root)}
    best.cache_clear()
    return result
