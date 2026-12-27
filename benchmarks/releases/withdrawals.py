"""Measure the weighted snapshot decision on a real dependency graph."""

import argparse

from trials import emit, trial  # isort: skip
from versions import grid  # isort: skip

from deferrals import solve, verify


def networkx_cut(scan, weights, flow):
    import networkx as nx

    graph = nx.DiGraph()
    source, sink = object(), object()
    for row in scan["rows"]:
        graph.add_edge(source, row, capacity=weights[row])
    for col in scan["columns"]:
        graph.add_edge(col, sink, capacity=weights[col])
    infinity = 1 + sum(weights.values())
    for row, statuses in zip(scan["rows"], scan["cells"], strict=True):
        for col, status in zip(scan["columns"], statuses, strict=True):
            if status != "pass":
                graph.add_edge(row, col, capacity=infinity)
    return nx.minimum_cut_value(graph, source, sink, flow_func=flow)


def controls(scan):
    rows, cols = scan["rows"], scan["columns"]
    return {
        "unit": dict.fromkeys(rows + cols, 1),
        "support": dict(
            zip(
                rows + cols,
                [1 + r.count("pass") for r in scan["cells"]]
                + [1 + c.count("pass") for c in zip(*scan["cells"], strict=True)],
                strict=True,
            )
        ),
    }


def anchored(scan, costs):
    prohibit = sum(costs.values()) + 1
    for row, statuses in zip(scan["rows"], scan["cells"], strict=True):
        for col, status in zip(scan["columns"], statuses, strict=True):
            if status == "pass":
                yield (row, col), costs | {row: prohibit, col: prohibit}


def run(repeats):
    import networkx as nx

    scan = grid()
    summary = {}
    for policy, costs in controls(scan).items():
        plans = []
        prices = []
        for anchor, weights in anchored(scan, costs):
            result = solve(scan, weights)
            verify(scan, result, weights)
            if set(result["withdraw"]).intersection(anchor):
                raise ValueError("withdrew a protected version")
            prices.append(weights)
            plans.append(result["cost"])
        runners = {
            "mergegrid": lambda prices=prices: [solve(scan, w)["cost"] for w in prices],
            "networkx_preflow": lambda prices=prices: [
                networkx_cut(scan, w, nx.algorithms.flow.preflow_push) for w in prices
            ],
            "networkx_edmonds_karp": lambda prices=prices: [
                networkx_cut(scan, w, nx.algorithms.flow.edmonds_karp) for w in prices
            ],
        }
        summary[policy] = {
            "costs": plans,
            "unconstrained": solve(scan, costs)["cost"],
            **trial(runners, plans, repeats),
        }
    return {
        "networkx": nx.__version__,
        "accepted": sum(r.count("pass") for r in scan["cells"]),
        "comparisons": summary,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repeats", type=int, choices=(6, 12, 24), default=24)
    emit(run(p.parse_args().repeats))
