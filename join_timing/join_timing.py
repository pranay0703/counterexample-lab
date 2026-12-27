"""Identify a fan-in's last reply under uncertain clock corrections."""

import argparse
import json
from itertools import product
from math import prod
from pathlib import Path


def integer(x):
    if type(x) is not int or abs(x) > 10**12:
        raise ValueError("expected integer time or cost of magnitude at most 10^12")
    return x


def bounds(pair, *, nonnegative=False):
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError("provide two inclusive integer bounds")
    lo, hi = map(integer, pair)
    if hi < lo or (nonnegative and lo < 0):
        raise ValueError("invalid time interval")
    return lo, hi


def validate(spec):
    clocks = spec["clocks"]
    events = spec["events"]
    edges = spec["transit"]
    join = spec["join"]
    if not isinstance(clocks, dict) or not 1 <= len(clocks) <= 8:
        raise ValueError("expected 1..8 clock domains")
    intervals = [bounds(pair) for pair in clocks.values()]
    if (0, 0) not in intervals:
        raise ValueError("fix a reference clock at [0,0]")
    if prod(hi - lo + 1 for lo, hi in intervals) > 8192:
        raise ValueError("more than 8192 clock assignments")
    if not isinstance(events, dict) or not 2 <= len(events) <= 64:
        raise ValueError("expected 2..64 events")
    for name, event in events.items():
        if (
            not isinstance(name, str)
            or not 1 <= len(name) <= 64
            or not isinstance(event, list)
            or len(event) != 2
            or event[0] not in clocks
        ):
            raise ValueError("expected [known clock, local timestamp] per named event")
        integer(event[1])
    if not isinstance(edges, list) or len(edges) > 128:
        raise ValueError("expected at most 128 transit constraints")
    for edge in edges:
        if (
            not isinstance(edge, list)
            or len(edge) != 4
            or not set(edge[:2]) <= events.keys()
        ):
            raise ValueError("expected [earlier, later, min, max] for known events")
        bounds(edge[2:], nonnegative=True)
    replies = join["replies"]
    if (
        not isinstance(replies, dict)
        or len(replies) < 2
        or not replies.keys() <= events.keys()
    ):
        raise ValueError("need at least two named replies")
    if join["resume"] not in events or join["resume"] in replies:
        raise ValueError("provide a separate resume event")
    if any(integer(lag) < 0 for lag in replies.values()):
        raise ValueError("reply travel time cannot be negative")
    bounds(join["wake_delay"], nonnegative=True)
    return intervals


def reconstruct(spec, corrections):
    """Replay a correction vector against transit and scheduler evidence."""
    clocks = spec["clocks"]
    if not isinstance(corrections, dict) or corrections.keys() != clocks.keys():
        raise ValueError("supply one correction per clock")
    for name, (lo, hi) in clocks.items():
        if not lo <= integer(corrections[name]) <= hi:
            raise ValueError(f"out-of-range correction for {name}")
    return _evaluate(spec, corrections)


def _evaluate(spec, corrections):
    """Evaluate a complete vector already checked against the clock domains."""
    times = {
        event: local + corrections[clock]
        for event, (clock, local) in spec["events"].items()
    }
    if any(not lo <= times[b] - times[a] <= hi for a, b, lo, hi in spec["transit"]):
        return None
    join = spec["join"]
    arrivals = {event: times[event] + lag for event, lag in join["replies"].items()}
    last = max(arrivals.values())
    wake = times[join["resume"]] - last
    if not join["wake_delay"][0] <= wake <= join["wake_delay"][1]:
        return None
    return {
        "corrections": corrections,
        "arrivals": arrivals,
        "wake_delay": wake,
        "last": tuple(sorted(event for event, t in arrivals.items() if t == last)),
    }


def narrowed(spec, intervals):
    """Tighten constant correction domains using necessary difference bounds."""
    domain = dict(zip(spec["clocks"], intervals, strict=True))
    join = spec["join"]
    # Every reply precedes wake by at least its travel time plus the
    # minimum scheduler delay. Only the final reply has the upper bound.
    edges = list(spec["transit"])
    for name, lag in join["replies"].items():
        edges.append((name, join["resume"], lag + join["wake_delay"][0], None))
    limits = []
    for first, second, lo, hi in edges:
        a, x = spec["events"][first]
        b, y = spec["events"][second]
        limits.append((a, b, lo + x - y))
        if hi is not None:
            limits.append((b, a, y - x - hi))
    for _ in range(len(domain)):
        changed = False
        for a, b, offset in limits:
            # correction[b] >= correction[a] + offset
            left, high = domain[a]
            low, right = domain[b]
            if left + offset > right or (a == b and offset > 0):
                return None
            if left + offset > low:
                domain[b] = (left + offset, right)
                changed = True
            if right - offset < high:
                domain[a] = (left, right - offset)
                changed = True
        if not changed:
            break
    return list(domain.values())


def worlds(spec, *, prune=True):
    intervals = validate(spec)
    if prune:
        intervals = narrowed(spec, intervals)
        if intervals is None:
            return
    for vector in product(*(range(lo, hi + 1) for lo, hi in intervals)):
        world = _evaluate(spec, dict(zip(spec["clocks"], vector, strict=True)))
        if world is not None:
            yield world


def outcomes(feasible):
    examples = {}
    counts = {}
    for w in feasible:
        label = w["last"]
        examples.setdefault(label, w)
        counts[label] = counts.get(label, 0) + 1
    return [
        {"assignments": counts[key], "example": examples[key]}
        for key in sorted(examples)
    ]


def validate_probes(spec):
    probes = spec["probes"]
    names = set()
    if not isinstance(probes, list) or len(probes) > 12:
        raise ValueError("list at most 12 optional probes")
    for p in probes:
        name = p["name"]
        if not isinstance(name, str) or not 1 <= len(name) <= 64 or name in names:
            raise ValueError("use distinct nonempty probe names up to 64 characters")
        names.add(name)
        if p["from"] not in spec["events"] or p["to"] not in spec["events"]:
            raise ValueError("unknown probe endpoint")
        if integer(p["width"]) <= 0 or integer(p["cost"]) <= 0:
            raise ValueError("probe widths and costs must be positive")


def readings(spec, world):
    def time(event):
        clock, local = spec["events"][event]
        return local + world["corrections"][clock]

    return tuple(
        (time(p["to"]) - time(p["from"])) // p["width"] for p in spec["probes"]
    )


def distinguish(spec, feasible):
    """Branch only on instruments separating a still-ambiguous pair."""
    probes = spec["probes"]
    outputs = [readings(spec, w) for w in feasible]
    indices = tuple(range(len(probes)))

    def collision(chosen):
        seen = {}
        for j, row in enumerate(outputs):
            signature = tuple(row[k] for k in chosen)
            i = seen.setdefault(signature, j)
            if feasible[i]["last"] != feasible[j]["last"]:
                return i, j
        return None

    def witness(pair, chosen):
        i, j = pair
        return {
            "same_readings": {probes[k]["name"]: outputs[i][k] for k in chosen},
            "worlds": [feasible[i], feasible[j]],
        }

    twins = collision(indices)
    if twins:
        return {"impossible": witness(twins, indices)}

    def score(keys):
        return sum(probes[k]["cost"] for k in keys), len(keys), keys

    best = score(indices)
    visited = set()

    def search(keys):
        nonlocal best
        rank = score(keys)
        if keys in visited or rank >= best:
            return
        visited.add(keys)
        pair = collision(keys)
        if not pair:
            best = rank
            return
        i, j = pair
        for k in sorted(indices, key=lambda k: probes[k]["cost"]):
            if outputs[i][k] != outputs[j][k]:
                search(tuple(sorted((*keys, k))))

    search(())
    cost, _, chosen = best
    dropping = {}
    for k in chosen:
        left = tuple(t for t in chosen if t != k)
        dropping[probes[k]["name"]] = witness(collision(left), left)
    decoder = {
        tuple(row[k] for k in chosen): w["last"]
        for row, w in zip(outputs, feasible, strict=True)
    }
    return {
        "cost": cost,
        "chosen": [probes[k]["name"] for k in chosen],
        "decode": [
            {"values": key, "last": value} for key, value in sorted(decoder.items())
        ],
        "drop_tests": dropping,
    }


def analyze(spec, *, prune=True):
    feasible = list(worlds(spec, prune=prune))
    validate_probes(spec)
    if not feasible:
        return {"status": "inconsistent"}
    return {
        "status": "feasible",
        "assignments": len(feasible),
        "outcomes": outcomes(feasible),
        **distinguish(spec, feasible),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", help="JSON file or demo")
    arg = parser.parse_args().trace
    try:
        path = Path(__file__).with_name("checkout.json") if arg == "demo" else Path(arg)
        if path.stat().st_size > 100000:
            raise ValueError("trace exceeds 100 kB")
        print(
            json.dumps(analyze(json.loads(path.read_text(encoding="utf-8"))), indent=2)
        )
    except (KeyError, TypeError, OSError, ValueError) as exc:
        parser.error(str(exc))
