"""Reconstruct outage duration from overlapping rounded reports."""

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

EXAMPLE = Path(__file__).with_name("shifts.json")


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"expected an integer within {minimum}..{maximum}")
    return value


def parse(spec):
    ticks = integer(spec["ticks"], 1, 64)
    ceiling = integer(spec["ceiling"], 1, 15)
    change = integer(spec["max_change"], 0, ceiling)
    low = integer(spec["offline_at_most"], 0, ceiling)
    means = spec["means"]
    if not isinstance(means, list) or len(means) > 10:
        raise ValueError("expected a list of at most ten means")
    for report in means:
        if not isinstance(report, list) or len(report) != 3:
            raise ValueError("each mean needs [start,stop,value]")
        a, b, m = report
        integer(a, 0, ticks - 1)
        integer(b, a + 1, ticks)
        integer(m, 0, ceiling)
    return ticks, ceiling, change, low, means


@dataclass
class Paths:
    count: int
    example: bytes
    starts: int  # union of start ticks for runs tying the longest duration


@dataclass
class Budget:
    left: int = 2_000_000

    def charge(self, n):
        self.left -= n
        if self.left < 0:
            raise ValueError(
                "transition budget exceeded, reduce the horizon or number of windows"
            )


def suffix_bounds(ticks, ceiling, change):
    """Extreme sums on the next k ticks given the last reading."""
    table = []
    for last in range(ceiling + 1):
        sums = [(0, 0)]
        for k in range(1, ticks):
            lo, hi = sums[-1]
            sums.append(
                (lo + max(0, last - k * change), hi + min(ceiling, last + k * change))
            )
        table.append(sums)
    return table


def feasible_values(ticks, ceiling, change, means, bounds):
    """Tight per-tick envelopes from the two extreme ramps through a value."""
    floors = [0] * ticks
    caps = [ceiling] * ticks
    for start, end, average in means:
        width = end - start
        # A signal with mean rounding to m must have integer sum in
        # [ceil((m-1/2)n), ceil((m+1/2)n)). Test one side at a time.
        minimum = average * width - width // 2
        limit = average * width + (width + 1) // 2
        for t in range(start, end):
            left, right = t - start, end - t - 1
            lo, hi = floors[t], caps[t]
            while (
                lo <= hi and lo + bounds[lo][left][1] + bounds[lo][right][1] < minimum
            ):
                lo += 1
            while hi >= lo and hi + bounds[hi][left][0] + bounds[hi][right][0] >= limit:
                hi -= 1
            if lo > hi:
                return None
            floors[t], caps[t] = lo, hi

    # A bound imposed by one window also constrains ticks outside it.
    for direction in (range(1, ticks), range(ticks - 2, -1, -1)):
        for t in direction:
            prior = t - direction.step
            floors[t] = max(floors[t], floors[prior] - change)
            caps[t] = min(caps[t], caps[prior] + change)
            if floors[t] > caps[t]:
                return None
    return list(zip(floors, caps, strict=True))


def enumerate_paths(ticks, ceiling, change, low, means, budget, *, track=True):
    bounds = suffix_bounds(ticks, ceiling, change)
    domains = feasible_values(ticks, ceiling, change, means, bounds)
    if domains is None:
        return {}
    # Key: last value, partial sums of active windows, trailing and peak run.
    layer = {(None, (0,) * len(means), 0, 0): Paths(1, b"", 0)}
    for t, (floor, cap) in enumerate(domains):
        active = [i for i, (a, b, _) in enumerate(means) if a <= t < b]
        following = {}
        for (prev, sums, tail, peak), paths in layer.items():
            values = (
                range(floor, cap + 1)
                if prev is None
                else range(max(floor, prev - change), min(cap, prev + change) + 1)
            )
            budget.charge(len(values))
            for value in values:
                updated = list(sums)
                for i in active:
                    a, b, m = means[i]
                    total = sums[i] + value
                    # A half rounds up. Check whether any completion can reach
                    # the interval before retaining a partial sum.
                    lo, hi = bounds[value][b - t - 1]
                    if 2 * (total + lo) >= (2 * m + 1) * (b - a) or 2 * (total + hi) < (
                        2 * m - 1
                    ) * (b - a):
                        break
                    updated[i] = total if t + 1 < b else 0
                else:
                    run = tail + 1 if track and value <= low else 0
                    key = (value, tuple(updated), run, max(peak, run))
                    starts = paths.starts if run <= peak else 0
                    if run and run >= peak:
                        starts |= 1 << (t + 1 - run)
                    if key in following:
                        following[key].count += paths.count
                        following[key].starts |= starts
                    else:
                        if len(following) >= 50_000:
                            raise ValueError(
                                "state budget exceeded, simplify the reports"
                            )
                        following[key] = Paths(
                            paths.count, paths.example + bytes([value]), starts
                        )
        layer = following
        if not layer:
            break
    return layer


def conflict(args, budget):
    """Test report subsets in size order, retaining a path for each deletion."""
    *rules, means = args
    indices = range(len(means))

    def possible(group):
        layer = enumerate_paths(*rules, [means[i] for i in group], budget, track=False)
        return next(iter(layer.values()), None)

    for n in range(1, len(means) + 1):
        for group in combinations(indices, n):
            if n < len(means) and possible(group) is not None:
                continue
            evidence = {}
            for dropped in group:
                path = possible([i for i in group if i != dropped])
                if path is None:
                    raise RuntimeError("nonminimal conflict")
                evidence[dropped] = list(path.example)
            return {
                "histories": 0,
                "minimum_conflict": list(group),
                "drop_examples": evidence,
            }
    raise RuntimeError("no conflict found")


def solve(spec):
    args = parse(spec)
    budget = Budget()
    layer = enumerate_paths(*args, budget)
    if not layer:
        return conflict(args, budget)
    counts = defaultdict(int)
    starts = defaultdict(int)
    examples = {}
    for (_, _, _, peak), paths in layer.items():
        counts[peak] += paths.count
        starts[peak] |= paths.starts
        examples[peak] = paths.example

    def describe(peak):
        return {
            "ticks": peak,
            "example": list(examples[peak]),
            "possible_starts": [i for i in range(args[0]) if starts[peak] >> i & 1],
        }

    return {
        "histories": sum(counts.values()),
        "by_longest_run": dict(sorted(counts.items())),
        "minimum": describe(min(counts)),
        "maximum": describe(max(counts)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="demo or JSON file")
    arg = parser.parse_args().input
    try:
        data = json.loads((EXAMPLE if arg == "demo" else Path(arg)).read_text())
        print(json.dumps(solve(data), indent=2))
    except (TypeError, ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
