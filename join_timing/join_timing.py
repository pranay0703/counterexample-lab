"""Identify a fan-in's last reply under uncertain clock corrections."""

from itertools import product
from math import prod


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


def worlds(spec):
    intervals = validate(spec)
    for vector in product(*(range(lo, hi + 1) for lo, hi in intervals)):
        world = reconstruct(spec, dict(zip(spec["clocks"], vector, strict=True)))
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
