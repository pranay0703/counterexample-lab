"""Which function ran the most ticks between stack samples?"""

import argparse
import json
from collections import Counter
from functools import cache
from itertools import combinations
from pathlib import Path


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


def bridge(source, target):
    """Fewest single-frame transitions and mandatory pushes, ignoring graph edges."""
    common = 0
    for left, right in zip(source, target, strict=False):
        if left != right:
            break
        common += 1
    return len(source) + len(target) - 2 * common, Counter(target[common:])


def timelines(spec):
    """Enumerate paths, one call, return or stay per edge, ending back at root."""
    ticks, period, graph, root = validate(spec)
    remaining = Counter(spec["entries"])
    remaining[root] -= 1
    if remaining[root] < 0:
        return []
    samples = {i * period: tuple(s) for i, s in enumerate(spec["samples"])}
    if samples.get(ticks - 1, (root,)) != (root,):
        return []
    samples[ticks - 1] = (root,)

    # Count unavoidable future pushes between successive sampled stacks.
    # Retaining the full common prefix spends the fewest entries per function.
    future = Counter()
    next_sample = {}
    for tick in range(ticks - 2, -1, -1):
        if tick + 1 in samples:
            stop = tick + 1
            target = samples[stop]
        next_sample[tick] = (stop, target, future)
        if tick in samples:
            current = samples[tick]
            distance, pushes = bridge(current, target)
            if distance > stop - tick:
                return []
            future = future + pushes
    if not future <= remaining:
        return []
    paths = []
    history = []
    visits = 0

    def walk(stack, calls_left):
        nonlocal visits
        visits += 1
        if visits > 150000:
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
        if i not in samples:
            stop, target, later = next_sample[i]
            distance, pushes = bridge(stack, target)
            if distance > stop - i or not (pushes + later) <= remaining:
                return
        history.append(stack)
        if i == ticks - 1:
            if len(paths) >= 1024:
                raise ValueError("more than 1,024 timelines, add observations")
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


def plan(paths, probes):
    labels = list(map(winners, paths))

    def collision(ticks):
        first = {}
        for i, path in enumerate(paths):
            key = tuple(path[t] for t in ticks)
            j = first.setdefault(key, i)
            if labels[i] != labels[j]:
                return [witness(paths[j]), witness(path)]
        return None

    twins = collision(probes)
    if twins:
        return {"impossible": twins}

    fixed = next(
        subset
        for k in range(len(probes) + 1)
        for subset in combinations(probes, k)
        if collision(subset) is None
    )
    # A tick already asked is constant in its descendants. Dropping all
    # constant ticks makes the set of surviving timelines a complete state.
    choices = {}

    @cache
    def depth(ids):
        if depth.cache_info().misses > 20000:
            raise ValueError("adaptive search exceeded 20,000 states")
        if all(labels[i] == labels[ids[0]] for i in ids):
            return 0
        best = len(probes) + 1
        for tick in probes:
            children = {}
            for i in ids:
                children.setdefault(paths[i][tick], []).append(i)
            if len(children) == 1:
                continue
            cost = 1 + max(depth(tuple(group)) for group in children.values())
            if cost < best:
                best = cost
                choices[ids] = tick
                if best == 1:
                    break
        return best

    def tree(ids):
        if not depth(ids):
            return {"hot": labels[ids[0]]}
        tick = choices[ids]
        groups = {}
        for i in ids:
            groups.setdefault(paths[i][tick], []).append(i)
        return {
            "tick": tick,
            "branches": [
                {"stack": stack, "then": tree(tuple(group))}
                for stack, group in sorted(groups.items())
            ],
        }

    root = tuple(range(len(paths)))
    return {"fixed": fixed, "adaptive_depth": depth(root), "policy": tree(root)}


def analyze(spec):
    paths = timelines(spec)
    probes = spec["available"]
    if (
        not isinstance(probes, list)
        or len(probes) > 10
        or any(type(t) is not int or not 0 <= t < spec["ticks"] for t in probes)
        or len(set(probes)) != len(probes)
    ):
        raise ValueError("provide up to ten different zero-based ticks")
    if not paths:
        return {"status": "inconsistent"}
    return {"status": "feasible", **ambiguity(paths), **plan(paths, sorted(probes))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", help="JSON profile file or demo")
    arg = parser.parse_args().profile
    try:
        file = Path(__file__).with_name("profile.json") if arg == "demo" else Path(arg)
        if file.stat().st_size > 100000:
            raise ValueError("profile exceeds 100 kB")
        print(
            json.dumps(analyze(json.loads(file.read_text(encoding="utf-8"))), indent=2)
        )
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
