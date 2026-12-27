"""Exact nearest-rank percentile limits from histogram counts and duration sums."""

import argparse
import json
from bisect import bisect_left
from pathlib import Path

from observed import integer, parse


def stretch(width, capacities, need):
    """Largest d for which at least need samples can move d from an endpoint."""

    def enough(distance):
        left = need
        for n, budget in capacities:
            left -= min(n, budget // distance)
            if left <= 0:
                return True
        return False

    if width == 0 or enough(width):
        return width
    low, high = 0, width
    while low + 1 < high:
        mid = (low + high) // 2
        if enough(mid):
            low = mid
        else:
            high = mid
    return low


def bounds(spec, percentiles):
    """Return attainable endpoints individually. Different ranks may require different histories."""
    ranges, _, windows = parse(spec)
    total = spec["rows"][-1][0]
    if not total:
        raise ValueError("no requests")
    requested = sorted({integer(p, low=1, high=100) for p in percentiles})
    if not requested:
        raise ValueError("supply percentiles from 1 to 100")
    edges = [0, *spec["rows"][-1][2:], total]
    ranks = {p: (p * total + 99) // 100 for p in requested}
    indices = {p: bisect_left(edges, k) - 1 for p, k in ranks.items()}
    groups = {j: ([], []) for j in set(indices.values())}
    for window in windows:
        low = high = 0
        for (a, b), n in zip(ranges, window.counts, strict=True):
            low += a * n
            high += b * n
        if not low <= window.total <= high:
            raise ValueError("inconsistent duration sum")
        for j, (down, up) in groups.items():
            if n := window.counts[j]:
                down.append((n, high - window.total))
                up.append((n, window.total - low))
    result = []
    for p, k in ranks.items():
        j = indices[p]
        a, b = ranges[j]
        down, up = groups[j]
        result.append(
            {
                "percentile": p,
                "rank": k,
                "minimum": b - stretch(b - a, down, k - edges[j]),
                "maximum": a + stretch(b - a, up, edges[j + 1] - k + 1),
            }
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    parser.add_argument("percentiles", type=int, nargs="*", default=[50, 90, 95, 99])
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                bounds(json.loads(args.transcript.read_text()), args.percentiles),
                indent=2,
            )
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
