"""Recover ordered binary addition trees from archived binary64 observations."""

import argparse
import json
import math
from functools import cache
from itertools import combinations, permutations
from pathlib import Path

DEMO = [{"x": [1e16, -1e16, 1, 1, 1], "sum": 3}, {"x": [1, 2, 3, 4, 5], "sum": 15}]


@cache
def trees(lo, hi):
    """Split a contiguous interval at each possible root."""
    if hi == lo + 1:
        return (lo,)
    return tuple(
        (a, b) for k in range(lo + 1, hi) for a in trees(lo, k) for b in trees(k, hi)
    )


def evaluate(t, x):
    if isinstance(t, int):
        return x[t]
    return evaluate(t[0], x) + evaluate(t[1], x)


def number(v):
    if type(v) not in (int, float) or not math.isfinite(v):
        raise ValueError("expected finite binary64 inputs")
    return float(v)


def probes(n):
    # With 2**54, adding one individually in either sign direction
    # rounds back to the large operand under ties-to-even.
    for i, j, k in permutations(range(n), 3):
        x = [0.0] * n
        x[i], x[j], x[k] = 2.0**54, -(2.0**54), 1.0
        yield x


def repairs(candidates, masks):
    """A tree determines exactly the set of observations it contradicts."""
    groups = {}
    for i in range(len(candidates)):
        bad = tuple(j for j, mask in enumerate(masks) if not (mask >> i & 1))
        groups.setdefault(bad, []).append(i)
    distance = min(map(len, groups))
    return [
        {"discard": list(bad), "tree_ids": ids}
        for bad, ids in sorted(groups.items())
        if len(bad) == distance
    ]


def audit_probe(groups, candidates, n):
    """Choose a trusted follow-up to distinguish possible logging errors."""
    owners = {i: j for j, group in enumerate(groups) for i in group["tree_ids"]}
    best = (len(groups), len(owners))
    chosen = None
    for x in probes(n):
        branches = {}
        for i, j in owners.items():
            result = evaluate(candidates[i], x).hex()
            branches.setdefault(result, {}).setdefault(j, []).append(i)
        score = (
            max(map(len, branches.values())),
            max(sum(map(len, b.values())) for b in branches.values()),
        )
        if score < best:
            best = score
            chosen = {
                "x": x,
                "worst_repairs": score[0],
                "worst_trees": score[1],
                "by_answer": branches,
            }
    return chosen


def diagnose(rows, *, repair=False):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 16:
        raise ValueError("expected 1..16 records")
    n = len(rows[0]["x"])
    if not 2 <= n <= 8:
        raise ValueError("expected width 2..8")
    candidates = trees(0, n)
    masks = []
    for row in rows:
        if not isinstance(row["x"], list) or len(row["x"]) != n:
            raise ValueError("inconsistent width")
        x = list(map(number, row["x"]))
        y = number(row["sum"]).hex()
        masks.append(
            sum(1 << i for i, t in enumerate(candidates) if evaluate(t, x).hex() == y)
        )

    def intersect(indices):
        mask = (1 << len(candidates)) - 1
        for i in indices:
            mask &= masks[i]
        return mask

    ids = range(len(rows))
    live = intersect(ids)
    result = {
        "searched": len(candidates),
        "compatible": {i: t for i, t in enumerate(candidates) if live >> i & 1},
    }
    if not live:
        core = next(
            s
            for k in range(1, len(rows) + 1)
            for s in combinations(ids, k)
            if not intersect(s)
        )
        result["minimum_conflict_rows"] = core
        result["drop_row_witnesses"] = {
            i: candidates[intersect(set(core) - {i}).bit_length() - 1] for i in core
        }
        if repair:
            groups = repairs(candidates, masks)
            result["minimum_repairs"] = groups
            result["audit_probe"] = audit_probe(groups, candidates, n)
            result["repair_trees"] = {
                i: candidates[i] for group in groups for i in group["tree_ids"]
            }
    elif live.bit_count() > 1:
        best = live.bit_count()
        for x in probes(n):
            groups = {}
            for i, t in result["compatible"].items():
                groups.setdefault(evaluate(t, x).hex(), []).append(i)
            worst = max(map(len, groups.values()))
            if worst < best:
                best = worst
                result["probe"] = {
                    "x": x,
                    "worst_remaining": best,
                    "partitions": groups,
                }
        result.setdefault("probe", None)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", help="JSON file or demo")
    parser.add_argument(
        "--repair",
        action="store_true",
        help="also list minimum deletions for inconsistent logs",
    )
    args = parser.parse_args()
    try:
        rows = (
            DEMO if args.panel == "demo" else json.loads(Path(args.panel).read_text())
        )
        print(json.dumps(diagnose(rows, repair=args.repair), indent=2))
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        parser.error(str(exc))
