"""Withdraw the least-cost set of published snapshots from a compatibility grid."""

import argparse
import json
from collections import deque
from pathlib import Path


def problem(scan, weights, mode):
    rows, cols, cells = scan["rows"], scan["columns"], scan["cells"]
    if (
        not all(isinstance(part, list) and part for part in [rows, cols, cells])
        or len(rows) * len(cols) > 256
    ):
        raise ValueError("expected a nonempty grid of up to 256 cells")
    ids = rows + cols
    if not all(isinstance(v, str) and v for v in ids) or len(set(ids)) != len(ids):
        raise ValueError("snapshot IDs must be distinct nonempty strings")
    if len(rows) != len(cells) or any(
        not isinstance(row, list) or len(row) != len(cols) for row in cells
    ):
        raise ValueError("wrong matrix dimensions")
    costs = {v: 1 for v in ids} if weights is None else weights
    if (
        not isinstance(costs, dict)
        or costs.keys() != set(ids)
        or any(type(x) is not int or x < 0 for x in costs.values())
    ):
        raise ValueError("provide one nonnegative integer cost per snapshot ID")
    if mode not in ("observed", "conservative"):
        raise ValueError("unknown policy")
    required = []
    missing = []
    for x, row in zip(rows, cells, strict=True):
        for y, status in zip(cols, row, strict=True):
            if status not in ("pass", "fail", "conflict", "unknown", "blocked"):
                raise ValueError("unrecognized result")
            if status not in ("pass", "fail"):
                missing.append([x, y, status])
            if status == "fail" or (mode == "conservative" and status != "pass"):
                required.append((x, y))
    return rows, cols, required, costs, missing


def reachable(graph, source):
    parent = {source: None}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for other, capacity in graph[node].items():
            if capacity > 0 and other not in parent:
                parent[other] = node
                queue.append(other)
    return parent


def solve(scan, weights=None, mode="conservative"):
    rows, cols, required, costs, missing = problem(scan, weights, mode)
    source, sink = object(), object()
    residual = {v: {} for v in (source, sink, *rows, *cols)}

    def edge(a, b, capacity):
        residual[a][b] = capacity
        residual[b][a] = 0

    for x in rows:
        edge(source, x, costs[x])
    for y in cols:
        edge(y, sink, costs[y])
    for x, y in required:
        edge(x, y, 1 + sum(costs.values()))

    while sink in (parents := reachable(residual, source)):
        node = sink
        path = []
        while node != source:
            path.append((parents[node], node))
            node = parents[node]
        delta = min(residual[a][b] for a, b in path)
        for a, b in path:
            residual[a][b] -= delta
            residual[b][a] += delta

    # Every optimal source side is closed under positive residual arcs.
    # The smallest contains source's descendants, the largest excludes sink's ancestors.
    reverse = {v: {w: residual[w][v] for w in adj} for v, adj in residual.items()}
    to_sink = reachable(reverse, sink)

    def status(v, row):
        if v in parents:
            return "never" if row else "forced"
        if v in to_sink:
            return "forced" if row else "never"
        return "optional"

    withdrawn = [x for x in rows if x not in parents] + [
        y for y in cols if y in parents
    ]
    return {
        "mode": mode,
        "withdraw": withdrawn,
        "cost": sum(costs[v] for v in withdrawn),
        "membership": {v: status(v, v in rows) for v in rows + cols},
        "charges": [[x, y, residual[y][x]] for x, y in required if residual[y][x]],
        "inconclusive": missing,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument(
        "--observed", action="store_true", help="cover only observed failures"
    )
    args = parser.parse_args()
    try:
        grid = json.loads(args.scan.read_text())
        weights = json.loads(args.weights.read_text()) if args.weights else None
        report = solve(grid, weights, "observed" if args.observed else "conservative")
        print(json.dumps(report, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as err:
        parser.error(str(err))
