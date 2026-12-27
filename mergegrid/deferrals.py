"""Withdraw the least-cost set of published snapshots from a compatibility grid."""

import argparse
import json
from collections import deque
from pathlib import Path


def validate(scan, weights):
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
    try:
        statuses = set().union(*cells)
    except TypeError as exc:
        raise ValueError("unrecognized result") from exc
    if not statuses <= {"pass", "fail", "conflict", "unknown", "blocked"}:
        raise ValueError("unrecognized result")
    return rows, cols, cells, costs


def problem(scan, weights, mode):
    rows, cols, cells, costs = validate(scan, weights)
    if mode not in ("observed", "conservative"):
        raise ValueError("unknown policy")
    required = []
    missing = []
    for x, row in zip(rows, cells, strict=True):
        for y, status in zip(cols, row, strict=True):
            if status not in ("pass", "fail"):
                missing.append([x, y, status])
            if status == "fail" or (mode == "conservative" and status != "pass"):
                required.append((x, y))
    return rows, cols, required, costs, missing


def reachable(graph, source, stop=None):
    parent = {source: None}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for other, capacity in graph[node].items():
            if capacity > 0 and other not in parent:
                parent[other] = node
                if other is stop:
                    return parent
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
    prohibit = 1 + sum(costs.values())
    for x, y in required:
        edge(x, y, prohibit)

    # Only the final, unsuccessful traversal needs the full source side.
    while sink in (parents := reachable(residual, source, sink)):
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


def verify(scan, report, weights=None, mode="conservative"):
    """Check the cover, lower bound and all classifications without rerunning flow."""
    rows, cols, edges, costs, missing = problem(scan, weights, mode)
    if report["mode"] != mode or report["inconclusive"] != missing:
        raise ValueError("different coverage policy or inconclusive cells")
    chosen = report["withdraw"]
    if (
        not isinstance(chosen, list)
        or len(set(chosen)) != len(chosen)
        or not set(chosen) <= costs.keys()
    ):
        raise ValueError("unknown or duplicate snapshot")
    if any(a not in chosen and b not in chosen for a, b in edges):
        raise ValueError("uncovered pair")
    cost = sum(costs[v] for v in chosen)
    if type(report["cost"]) is not int or cost != report["cost"]:
        raise ValueError("incorrect cost")

    remaining = costs.copy()
    positive = set()
    total = 0
    if not isinstance(report["charges"], list):
        raise ValueError("expected a list of edge charges")
    for a, b, value in report["charges"]:
        if (
            (a, b) not in edges
            or (a, b) in positive
            or type(value) is not int
            or value <= 0
        ):
            raise ValueError("invalid edge charge")
        positive.add((a, b))
        remaining[a] -= value
        remaining[b] -= value
        total += value
    if min(remaining.values()) < 0 or total != cost:
        raise ValueError("charges do not certify this minimum")

    # Equality with the lower bound forbids paying for slack vertices or
    # charging a positive edge twice. Propagate these implications directly.
    never = {v for v, slack in remaining.items() if slack}
    forced = set()
    while True:
        before = len(never) + len(forced)
        for a, b in edges:
            if a in never:
                forced.add(b)
            if b in never:
                forced.add(a)
            if (a, b) in positive:
                if a in forced:
                    never.add(b)
                if b in forced:
                    never.add(a)
        if before == len(never) + len(forced):
            break
    # All undecided rows and no undecided columns, or vice versa, complete
    # the forced set at exactly the certified cost.
    unknown = set(rows + cols) - forced - never
    for part in (rows, cols):
        cover = forced | (unknown & set(part))
        if sum(costs[v] for v in cover) != cost or any(
            a not in cover and b not in cover for a, b in edges
        ):
            raise ValueError("invalid optimal cover classification")
    membership = {
        v: "forced" if v in forced else "never" if v in never else "optional"
        for v in costs
    }
    if report["membership"] != membership:
        raise ValueError("wrong membership")
    return {"verified": True, "minimum_cost": cost, "covered_pairs": len(edges)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan", type=Path)
    parser.add_argument(
        "--verify", type=Path, help="validate a plan against this scan and policy"
    )
    parser.add_argument("--weights", type=Path)
    parser.add_argument(
        "--observed", action="store_true", help="cover only observed failures"
    )
    args = parser.parse_args()
    try:
        grid = json.loads(args.scan.read_text())
        weights = json.loads(args.weights.read_text()) if args.weights else None
        mode = "observed" if args.observed else "conservative"
        report = (
            verify(grid, json.loads(args.verify.read_text()), weights, mode)
            if args.verify
            else solve(grid, weights, mode)
        )
        print(json.dumps(report, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as err:
        parser.error(str(err))
