"""Check all protected release pairs against batched flow and nested sets."""

import argparse
from itertools import combinations

import numpy as np
import scipy
from scipy.sparse import csr_array
from scipy.sparse.csgraph import maximum_flow

from trials import emit, trial  # isort: skip
from anchors import protected
from deferrals import solve, validate
from versions import grid
from withdrawals import anchored, controls


def nested(scan, prices):
    """For a laminar family each nonempty intersection is one of its members."""
    rows, cols, _, _ = validate(scan, prices)
    valid = {
        x: frozenset(y for y, s in zip(cols, row, strict=True) if s == "pass")
        for x, row in zip(rows, scan["cells"], strict=True)
    }
    groups = set(valid.values()) - {frozenset()}
    if any(
        not a.isdisjoint(b) and not (a <= b or b <= a)
        for a, b in combinations(groups, 2)
    ):
        raise ValueError("row neighborhoods must be nested or disjoint")
    costs = {}
    for group in groups:
        left = {x for x in rows if group <= valid[x]}
        cost = sum(prices[x] for x in rows if x not in left) + sum(
            prices[y] for y in cols if y not in group
        )
        for x in left:
            for y in group:
                costs[x, y] = min(cost, costs.get((x, y), cost))
    return [costs[x, y] for x in rows for y in cols if y in valid[x]]


def batched(scan, prices, method):
    # Equal neighborhoods may be merged. Keeping one such vertex permits
    # keeping all its twins at no extra cost, including a protected endpoint.
    rows, cols, cells = scan["rows"], scan["columns"], scan["cells"]

    def group(ids, vectors):
        labels = {}
        weights = []
        representatives = []
        mapping = []
        for index, (name, status) in enumerate(zip(ids, vectors, strict=True)):
            key = tuple(s == "pass" for s in status)
            if key not in labels:
                labels[key] = len(labels)
                weights.append(0)
                representatives.append(index)
            label = labels[key]
            mapping.append(label)
            weights[label] += prices[name]
        return mapping, weights, representatives

    left, a, ix = group(rows, cells)
    right, b, iy = group(cols, zip(*cells, strict=True))
    anchors = [
        (left[i], right[j])
        for i, row in enumerate(cells)
        for j, s in enumerate(row)
        if s == "pass"
    ]
    blocks = dict.fromkeys(anchors)
    if not blocks:
        return []
    # Each component has distinct vertices except for source and sink.
    # Disallow cutting a protected endpoint or a failing cell.
    inf = sum(prices.values()) + 1
    if len(blocks) * inf > np.iinfo(np.int32).max:
        raise ValueError("outside this benchmark's integer capacity range")
    n, m = len(a), len(b)
    size = n + m
    mask = np.array([[cells[i][j] != "pass" for j in iy] for i in ix])
    bad_i, bad_j = np.nonzero(mask)
    offsets = np.arange(len(blocks))[:, None] * size + 1
    source, sink = 0, 1 + len(blocks) * size
    starts = offsets + np.arange(n)
    ends = offsets + n + np.arange(m)
    i, j = np.array(list(blocks)).T
    first = np.tile(a, (len(blocks), 1))
    last = np.tile(b, (len(blocks), 1))
    first[np.arange(len(blocks)), i] = inf
    last[np.arange(len(blocks)), j] = inf
    u = np.concatenate(
        (np.zeros(starts.size, int), starts[:, bad_i].ravel(), ends.ravel())
    )
    v = np.concatenate(
        (starts.ravel(), ends[:, bad_j].ravel(), np.full(ends.size, sink))
    )
    caps = np.concatenate(
        (first.ravel(), np.full(len(blocks) * len(bad_i), inf), last.ravel())
    )
    graph = csr_array((caps, (u, v)), shape=(sink + 1, sink + 1), dtype=np.int32)
    result = maximum_flow(graph, source, sink, method=method)
    values = result.flow[[0], :].toarray()[0, starts].sum(axis=1)
    if sum(values) != result.flow_value:
        raise ValueError("block flows do not sum to global flow")
    costs = dict(zip(blocks, map(int, values), strict=True))
    return [costs[key] for key in anchors]


def compare(scan, prices, rounds):
    expected = [solve(scan, w)["cost"] for _, w in anchored(scan, prices)]
    methods = {
        "rectangles": lambda: [p["cost"] for p in protected(scan, prices)["plans"]],
        "laminar": lambda: nested(scan, prices),
        "dinic": lambda: batched(scan, prices, "dinic"),
        "edmonds_karp": lambda: batched(scan, prices, "edmonds_karp"),
    }
    return {"costs": expected, **trial(methods, expected, rounds)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rounds", type=int, choices=(24, 120), default=120)
    args = p.parse_args()
    scan = grid()
    emit(
        {
            "scipy": scipy.__version__,
            "numpy": np.__version__,
            "comparisons": {
                name: compare(scan, prices, args.rounds)
                for name, prices in controls(scan).items()
            },
        }
    )
