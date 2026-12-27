"""How many tag values suffice to resolve two offline package pins?"""

import argparse
from itertools import combinations

from trials import emit, trial
from versions import policy

from intenttags import solve, verify


def clique(spec):
    """Lower bound only. Every disjoint cell pair requires distinct tags."""
    import networkx as nx

    cells = [[set(c) for c in row] for row in spec["allowed"]]

    def bound(matrix):
        g = nx.Graph()
        g.add_nodes_from(range(len(matrix)))
        g.add_edges_from(
            (i, j)
            for i, j in combinations(range(len(matrix)), 2)
            if any(a.isdisjoint(b) for a, b in zip(matrix[i], matrix[j], strict=True))
        )
        return max(map(len, nx.find_cliques(g)))

    return max(bound(cells), bound(list(zip(*cells, strict=True))))


def run(repeats):
    import networkx as nx

    panels = [policy(i) for i in range(11)]
    expected = []
    for spec in panels:
        full = solve(spec, direct=False)
        direct = solve(spec)
        if not verify(spec, direct) or not verify(spec, full):
            raise ValueError("invalid encoder")
        expected.append(full["alphabet"])
    if expected != [clique(spec) for spec in panels]:
        raise ValueError("inconclusive lower bound")
    runners = {
        "direct": lambda: [solve(spec)["alphabet"] for spec in panels],
        "search": lambda: [solve(spec, direct=False)["alphabet"] for spec in panels],
    }
    return {
        "networkx": nx.__version__,
        "alphabet": expected,
        **trial(runners, expected, repeats),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repeats", type=int, choices=(2, 4, 6, 8), default=6)
    emit(run(p.parse_args().repeats))
