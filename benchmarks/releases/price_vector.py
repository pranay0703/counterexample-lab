"""Compare equal-output batch prices with a grouped, nested-set shortcut."""

from itertools import combinations

from trials import emit, trial  # isort: skip
from anchors import price_vector, protected
from deferrals import validate
from versions import grid
from withdrawals import controls


def grouped(scan, weights):
    rows, cols, cells, prices = validate(scan, weights)
    groups = {}
    order = []
    for x, row in zip(rows, cells, strict=True):
        key = tuple(row)
        order.append(key)
        groups[key] = groups.get(key, 0) + prices[x]
    neighbors = {
        row: tuple(y for y, s in zip(cols, row, strict=True) if s == "pass")
        for row in groups
    }
    masses = {}
    keys = {row: frozenset(ys) for row, ys in neighbors.items()}
    for row, subset in keys.items():
        if subset:
            masses[subset] = masses.get(subset, 0) + groups[row]
    for a, b in combinations(masses, 2):
        if not a.isdisjoint(b) and not (a <= b or b <= a):
            raise ValueError("crossing supports")
    total = sum(prices.values())
    minima = {}
    for subset in masses:
        kept = sum(p for other, p in masses.items() if subset <= other) + sum(
            map(prices.__getitem__, subset)
        )
        for other in masses:
            if subset <= other:
                for y in subset:
                    k = other, y
                    if k not in minima or total - kept < minima[k]:
                        minima[k] = total - kept
    by_group = {
        row: [minima[keys[row], y] for y in ys] for row, ys in neighbors.items()
    }
    return [v for key in order for v in by_group[key]]


def compare(scan, prices):
    methods = {
        "price_vector": lambda: price_vector(scan, prices),
        "grouped": lambda: grouped(scan, prices),
        "plans": lambda: [p["cost"] for p in protected(scan, prices)["plans"]],
    }
    return trial(methods, methods["plans"](), 120)


if __name__ == "__main__":
    scan = grid()
    emit({"comparisons": {k: compare(scan, w) for k, w in controls(scan).items()}})
