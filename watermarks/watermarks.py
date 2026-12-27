"""Enumerate attainable event-time window outputs under partially ordered delivery."""

import argparse
import json
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Schedule:
    order: tuple[str, ...]
    totals: tuple[int, ...]
    lost: tuple[str, ...]


def integer(n):
    return type(n) is int and -(10**9) <= n <= 10**9


class Stream:
    def __init__(self, spec):
        ends = spec["ends"]
        sources = spec["producers"]
        if (
            not isinstance(ends, list)
            or not 1 <= len(ends) <= 8
            or not all(integer(n) and n > 0 for n in ends)
            or ends != sorted(set(ends))
        ):
            raise ValueError("ends must be 1..8 strictly increasing positive integers")
        if not isinstance(sources, dict) or not 1 <= len(sources) <= 4:
            raise ValueError("expected 1..4 producers")
        self.ends = ends
        self.sources = tuple(sources)
        self.events = {}
        self.depends = {}
        for source, actions in sources.items():
            if not isinstance(actions, list) or not actions:
                raise ValueError("expected a nonempty list per source")
            mark = 0
            active = True
            previous = None
            for event in actions:
                if not isinstance(event, list) or len(event) < 2:
                    raise ValueError("expected [name, kind, ...]")
                name, kind, *args = event
                if (
                    not isinstance(name, str)
                    or not 1 <= len(name) <= 50
                    or name in self.events
                ):
                    raise ValueError("use unique event IDs of 1..50 characters")
                if kind == "resume" and not active and not args:
                    active = True
                elif kind == "idle" and active and not args:
                    active = False
                elif (
                    kind == "mark"
                    and active
                    and len(args) == 1
                    and integer(args[0])
                    and mark <= args[0]
                ):
                    mark = args[0]
                elif (
                    kind == "data"
                    and active
                    and len(args) == 2
                    and all(map(integer, args))
                    and 0 <= args[0] < ends[-1]
                ):
                    pass
                else:
                    raise ValueError(f"invalid action or producer state for {name}")
                self.events[name] = (source, kind, args)
                self.depends[name] = set() if previous is None else {previous}
                previous = name
        if len(self.events) > 10:
            raise ValueError("at most 10 events")
        before = spec.get("before", [])
        if not isinstance(before, list):
            raise ValueError("expected a list of dependencies")
        for edge in before:
            if (
                not isinstance(edge, list)
                or len(edge) != 2
                or not all(node in self.events for node in edge)
            ):
                raise ValueError("each dependency must name two events")
            self.depends[edge[1]].add(edge[0])

    def orders(self, prefix=()):
        if len(prefix) == len(self.events):
            yield prefix
            return
        emitted = set(prefix)
        for name in sorted(self.events.keys() - emitted):
            if self.depends[name] <= emitted:
                yield from self.orders((*prefix, name))

    def replay(self, order, trace=None):
        if len(order) != len(self.events) or set(order) != self.events.keys():
            raise ValueError("supply each event exactly once")
        active = set(self.sources)
        marks = dict.fromkeys(active, 0)
        watermark = 0
        totals = [0] * len(self.ends)
        lost = []
        seen = set()
        for name in order:
            if not self.depends[name] <= seen:
                raise ValueError(f"out of order: {name}")
            seen.add(name)
            source, kind, args = self.events[name]
            if kind == "idle":
                active.remove(source)
            elif kind == "resume":
                active.add(source)
            elif kind == "mark":
                marks[source] = args[0]
            else:
                time, value = args
                bucket = bisect_right(self.ends, time)
                if self.ends[bucket] <= watermark:
                    lost.append(name)
                else:
                    totals[bucket] += value
            if active:
                watermark = max(watermark, min(marks[s] for s in active))
            if trace is not None:
                trace.append(
                    {
                        "event": name,
                        "watermark": watermark,
                        "dropped": name in lost,
                        "totals": totals.copy(),
                    }
                )
        return Schedule(tuple(order), tuple(totals), tuple(lost))

    def schedules(self):
        runs = [self.replay(order) for order in self.orders()]
        if not runs:
            raise ValueError("base dependencies are cyclic")
        return runs


def witness(s):
    return {"order": s.order, "totals": s.totals, "dropped": s.lost}


def attainable(stream, runs):
    outcomes = {}
    for s in runs:
        row = outcomes.setdefault(s.totals, {"count": 0, "witness": witness(s)})
        row["count"] += 1
    if not runs:
        raise ValueError("no valid schedules")
    bounds = []
    for i, end in enumerate(stream.ends):
        minimum = min(runs, key=lambda s, i=i: s.totals[i])
        maximum = max(runs, key=lambda s, i=i: s.totals[i])
        bounds.append({"end": end, "min": witness(minimum), "max": witness(maximum)})
    return {
        "schedules": len(runs),
        "lossless": sum(not s.lost for s in runs),
        "outputs": [outcomes[k] for k in sorted(outcomes)],
        "bounds": bounds,
    }


def plan(stream, runs, fences):
    """Aggregate over supersets of satisfied fences to evaluate each plan exactly."""
    if not isinstance(fences, list) or len(fences) > 12:
        raise ValueError("expected up to 12 candidate fences")
    for f in fences:
        if (
            not isinstance(f, list)
            or len(f) != 3
            or f[0] not in stream.events
            or f[1] not in stream.events
            or not integer(f[2])
            or f[2] <= 0
        ):
            raise ValueError("a fence is [before, after, positive cost]")
    width = 1 << len(fences)
    counts = [0] * width
    bad = [None] * width
    example = [None] * width
    for run in runs:
        position = {name: i for i, name in enumerate(run.order)}
        mask = sum(
            1 << i for i, (a, b, _) in enumerate(fences) if position[a] < position[b]
        )
        counts[mask] += 1
        example[mask] = run
        if run.lost:
            bad[mask] = run
    # A plan accepts every schedule which obeys at least its required edges.
    # Propagate each superset down once per missing bit in a fixed order.
    for i in range(len(fences)):
        bit = 1 << i
        for mask in range(width):
            if mask & bit:
                continue
            counts[mask] += counts[mask | bit]
            bad[mask] = bad[mask] or bad[mask | bit]
            example[mask] = example[mask] or example[mask | bit]

    def score(mask):
        chosen = [i for i in range(len(fences)) if mask & (1 << i)]
        return sum(fences[i][2] for i in chosen), len(chosen), chosen

    audit = {"cyclic": counts.count(0), "lossy": sum(s is not None for s in bad)}
    valid = [m for m in range(width) if counts[m] and bad[m] is None]
    audit["lossless"] = len(valid)
    if not valid:
        # Every possible plan retaining a given lossless delivery can only
        # require edges it obeys. Exhibit a lossy delivery obeying them too.
        conflicts = []
        for m in range(width):
            if not counts[m] or any(
                counts[m | (1 << i)] for i in range(len(fences)) if not m & (1 << i)
            ):
                continue
            conflicts.append({"satisfied": score(m)[2], "loss": witness(bad[m])})
        return {"status": "impossible", "plans": audit, "maximal_conflicts": conflicts}
    best = min(valid, key=score)
    cost, _, chosen = score(best)
    return {
        "status": "lossless",
        "plans": audit,
        "selected": chosen,
        "cost": cost,
        "schedules": counts[best],
        "example": witness(example[best]),
        "drop_tests": [
            {"without": i, "loss": witness(bad[best ^ (1 << i)])} for i in chosen
        ],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", help="JSON file or demo")
    p.add_argument("--order", nargs="+", help="replay an explicit order of event IDs")
    args = p.parse_args()
    try:
        path = (
            Path(__file__).with_name("delayed.json")
            if args.file == "demo"
            else Path(args.file)
        )
        if path.stat().st_size > 131072:
            raise ValueError("scenario must fit in 128 KiB")
        spec = json.loads(path.read_text(encoding="utf-8"))
        stream = Stream(spec)
        if args.order:
            trace = []
            report = {**witness(stream.replay(args.order, trace)), "trace": trace}
        else:
            runs = stream.schedules()
            report = attainable(stream, runs)
            report["plan"] = plan(stream, runs, spec.get("fences", []))
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
