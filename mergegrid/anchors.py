"""Price withdrawals while protecting each passing snapshot pair in turn."""

import argparse
import json
from pathlib import Path

from deferrals import solve, validate


def intersections(masks, budget):
    """All nonempty intersections of nonempty sets of row neighborhoods."""
    closed = set()
    for mask in sorted(set(masks) - {0}):
        closed.update({mask & c for c in closed if mask & c})
        closed.add(mask)
        if len(closed) > budget:
            return None
    return sorted(closed)


def protected(scan, weights=None):
    rows, cols, cells, prices = validate(scan, weights)
    masks = []
    pairs = []
    for x, row in zip(rows, cells, strict=True):
        mask = 0
        for j, status in enumerate(row):
            if status == "pass":
                mask |= 1 << j
                pairs.append((x, cols[j]))
        masks.append(mask)
    total = sum(prices.values())
    groups = intersections(masks, len(rows) * len(cols))
    plans = []
    if groups is None:
        # Dense, almost complete graphs can have exponentially many rectangles.
        # The all-but-the-anchor withdrawal costs at most total.
        for x, y in pairs:
            plan = solve(scan, prices | {x: total + 1, y: total + 1})
            plans.append(
                {"keep": [x, y], "cost": plan["cost"], "withdraw": plan["withdraw"]}
            )
        return {"method": "cuts", "plans": plans}

    # Nonnegative prices mean some optimal retained set is maximal. Each
    # maximal rectangle is uniquely determined by its shared column mask.
    best = {}
    for g in groups:
        left, right, withdrawn = [], [], []
        cost = total
        for x, m in zip(rows, masks, strict=True):
            if m & g == g:
                left.append(x)
                cost -= prices[x]
            else:
                withdrawn.append(x)
        for j, y in enumerate(cols):
            if g & (1 << j):
                right.append(y)
                cost -= prices[y]
            else:
                withdrawn.append(y)
        for x in left:
            for y in right:
                if (x, y) not in best or cost < best[x, y][0]:
                    best[x, y] = cost, withdrawn
    for pair in pairs:
        cost, withdrawn = best[pair]
        plans.append({"keep": list(pair), "cost": cost, "withdraw": withdrawn.copy()})
    return {"method": "rectangles", "rectangles": len(groups), "plans": plans}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan", type=Path)
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    try:
        grid = json.loads(args.scan.read_text())
        costs = json.loads(args.weights.read_text()) if args.weights else None
        print(json.dumps(protected(grid, costs), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as err:
        parser.error(str(err))
