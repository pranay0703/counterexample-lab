"""Sharp bounds on the number of slow requests behind cumulative histogram samples."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Window:
    counts: tuple[int, ...]
    total: int


def integer(value, low=0, high=10**9):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"expected an integer in {low}..{high}")
    return value


def parse(spec):
    """Difference successive cumulative counters and adjacent bucket counts."""
    maximum = integer(spec["maximum"])
    threshold = integer(spec["slow_above"], high=maximum)
    buckets = spec["buckets"]
    rows = spec["rows"]
    if (
        not isinstance(buckets, list)
        or len(buckets) > 64
        or not isinstance(rows, list)
        or not 1 <= len(rows) <= 4096
    ):
        raise ValueError("supply at most 64 boundaries and 1..4096 scrapes")
    bounds = [integer(b, high=maximum - 1) for b in buckets]
    if sorted(set(bounds)) != bounds:
        raise ValueError("bucket bounds must increase")
    ranges = tuple(zip([0, *[b + 1 for b in bounds]], [*bounds, maximum], strict=True))
    previous = [0] * (2 + len(bounds))
    windows = []
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(previous):
            raise ValueError(f"wrong width at row {i}")
        integer(row[0], high=10**6)
        integer(row[1], high=row[0] * maximum)
        for count in row[2:]:
            integer(count, high=row[0])
        size, total, *prefix = [v - p for v, p in zip(row, previous, strict=True)]
        counts = tuple(
            b - a for a, b in zip([0, *prefix], [*prefix, size], strict=True)
        )
        if any(c < 0 for c in counts) or total < 0:
            raise ValueError(f"inconsistent increments or unmarked reset at row {i}")
        windows.append(Window(counts, total))
        previous = row
    return ranges, threshold, windows


def contributions(ranges, threshold, window):
    """Return the tight feasible interval of above-threshold counts."""
    low = high = fixed = 0
    crossing = None
    for (a, b), n in zip(ranges, window.counts, strict=True):
        low += n * a
        high += n * b
        if a > threshold:
            fixed += n
        elif threshold < b and n:
            crossing = a, b, n
    if not low <= window.total <= high:
        raise ValueError("inconsistent count, total or bucket readings")
    if not crossing:
        return fixed, fixed
    a, b, n = crossing
    # Relative to all n values at or below t, each extra slow value
    # increases the achievable minimum by t+1-a and maximum by b-t.
    missing = window.total - (high - n * (b - threshold))
    lower = max(0, -(-missing // (b - threshold)))
    upper = min(n, (window.total - low) // (threshold + 1 - a))
    return fixed + lower, fixed + upper


def construct(ranges, threshold, window, target):
    """Return a sorted [duration, multiplicity] histogram without expanding requests."""
    variable = target - sum(
        n for (a, _), n in zip(ranges, window.counts, strict=True) if a > threshold
    )
    cells = []
    for (a, b), n in zip(ranges, window.counts, strict=True):
        if a <= threshold < b:
            cells.extend([(a, threshold, n - variable), (threshold + 1, b, variable)])
        else:
            cells.append((a, b, n))
    slack = window.total - sum(a * n for a, _, n in cells)
    result = []
    for a, b, n in cells:
        if n:
            take = min(slack, n * (b - a))
            q, r = divmod(take, n)
            result.append([a + q, n - r])
            if r:
                result.append([a + q + 1, r])
            slack -= take
    if slack != 0:
        raise RuntimeError("could not spend exact duration sum")
    return result


def analyze(spec):
    ranges, threshold, windows = parse(spec)
    witnesses = []
    lo = hi = 0
    for window in windows:
        a, b = contributions(ranges, threshold, window)
        witnesses.append(
            {
                "min": construct(ranges, threshold, window, a),
                "max": construct(ranges, threshold, window, b),
            }
        )
        lo += a
        hi += b
    return {
        "requests": spec["rows"][-1][0],
        "min_slow": lo,
        "max_slow": hi,
        "windows": witnesses,
    }


def replay(spec, report):
    """Verify feasibility and metadata on a parsed input, without proving optimality."""
    requests = integer(report["requests"], high=10**6)
    if requests != spec["rows"][-1][0]:
        raise ValueError("witness has a different request count")
    minimum = integer(report["min_slow"], high=requests)
    integer(report["max_slow"], low=minimum, high=requests)
    for side in ("min", "max"):
        counts = [0] * len(spec["rows"][0])
        slow = 0
        for row, w in zip(spec["rows"], report["windows"], strict=True):
            for value, n in w[side]:
                integer(value, high=spec["maximum"])
                integer(n, low=1)
                counts[0] += n
                counts[1] += value * n
                for i, bound in enumerate(spec["buckets"], 2):
                    counts[i] += n * (value <= bound)
                slow += n * (value > spec["slow_above"])
            if counts != row:
                raise ValueError("witness does not reproduce the transcript")
        if slow != report[f"{side}_slow"]:
            raise ValueError("witness has a different slow count")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.file.read_text())
        answer = analyze(data)
        replay(data, answer)
        print(json.dumps(answer, indent=2))
    except (TypeError, KeyError, OSError, ValueError) as exc:
        parser.error(str(exc))
