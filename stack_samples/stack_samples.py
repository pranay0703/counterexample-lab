"""Which function ran the most ticks between stack samples?"""

from collections import Counter


def validate(spec):
    ticks = spec["ticks"]
    period = spec["period"]
    graph = spec["calls"]
    entries = spec["entries"]
    samples = spec["samples"]
    root = spec["root"]
    if type(ticks) is not int or not 2 <= ticks <= 24:
        raise ValueError("expected 2..24 ticks")
    if type(period) is not int or not 1 <= period <= ticks:
        raise ValueError("invalid sampling period")
    if not isinstance(graph, dict) or not 1 <= len(graph) <= 8 or root not in graph:
        raise ValueError("expected 1..8 functions and a root")
    for name, callees in graph.items():
        if not isinstance(name, str) or not 1 <= len(name) <= 48:
            raise ValueError("function names must be short strings")
        if (
            not isinstance(callees, list)
            or len(set(callees)) != len(callees)
            or not set(callees) <= graph.keys()
        ):
            raise ValueError("unknown or duplicate callee")
    if (
        not isinstance(entries, dict)
        or entries.keys() != graph.keys()
        or any(type(n) is not int or not 0 <= n <= ticks for n in entries.values())
    ):
        raise ValueError(
            "provide entry counts for each function, including the initial root"
        )
    if not isinstance(samples, list) or len(samples) != len(range(0, ticks, period)):
        raise ValueError("provide one stack at each multiple of period starting at 0")
    for sample in samples:
        if (
            not isinstance(sample, list)
            or not 1 <= len(sample) <= ticks
            or not set(sample) <= graph.keys()
        ):
            raise ValueError("expected nonempty stack of known functions")
    return ticks, period, graph, root


def timelines(spec):
    """Enumerate paths, one call, return or stay per edge, ending back at root."""
    ticks, period, graph, root = validate(spec)
    remaining = Counter(spec["entries"])
    remaining[root] -= 1
    if remaining[root] < 0:
        return []
    samples = {i * period: tuple(s) for i, s in enumerate(spec["samples"])}
    paths = []
    history = []
    visits = 0

    def walk(stack, calls_left):
        nonlocal visits
        visits += 1
        if visits > 150000 or len(paths) >= 1024:
            raise ValueError(
                "timeline limit exceeded, add observations or shorten the trace"
            )
        i = len(history)
        # Each remaining call needs a matching return. Every open non-root
        # frame needs its own return too. Unused edges allow the top to stay.
        if (
            2 * calls_left + len(stack) - 1 > ticks - i - 1
            or samples.get(i, stack) != stack
        ):
            return
        history.append(stack)
        if i == ticks - 1:
            paths.append(tuple(history))
        else:
            walk(stack, calls_left)
            if len(stack) > 1:
                walk(stack[:-1], calls_left)
            for dest in sorted(graph[stack[-1]]):
                if remaining[dest]:
                    remaining[dest] -= 1
                    walk((*stack, dest), calls_left - 1)
                    remaining[dest] += 1
        history.pop()

    walk((root,), sum(remaining.values()))
    return paths


def winners(path):
    counts = Counter(stack[-1] for stack in path)
    peak = max(counts.values())
    return tuple(sorted(k for k, v in counts.items() if v == peak))


def witness(path):
    return {
        "stacks": path,
        "exclusive": dict(Counter(s[-1] for s in path)),
        "hot": winners(path),
    }


def ambiguity(paths):
    first = {}
    for path in paths:
        first.setdefault(winners(path), path)
    keys = sorted(first, key=lambda k: (len(k), k))
    return {
        "timelines": len(paths),
        "hot_sets": keys,
        "witnesses": [witness(first[k]) for k in keys[:2]],
    }
