"""Sharp time-above-threshold bounds for an irregular, slope-limited trace."""

import argparse
import json
from collections import defaultdict
from fractions import Fraction as Q
from pathlib import Path

EXAMPLE = Path(__file__).with_name("example.json")


def rational(value):
    if type(value) not in (str, int) or len(str(value)) > 48:
        raise ValueError("expected short rational numbers")
    # Avoid unbounded decimal exponents in interactive inputs.
    if "e" in str(value).lower():
        raise ValueError("use integers, fixed decimals or fractions")
    try:
        return Q(value)
    except (ValueError, ZeroDivisionError) as err:
        raise ValueError(f"invalid rational {value!r}") from err


def pairs(items, limit):
    if (
        not isinstance(items, list)
        or not 1 <= len(items) <= limit
        or not all(isinstance(p, list) and len(p) == 2 for p in items)
    ):
        raise ValueError(f"expected 1..{limit} ordered pairs")
    return [(rational(a), rational(b)) for a, b in items]


def read(spec):
    slope = rational(spec["slope"])
    samples = pairs(spec["samples"], 128)
    levels = pairs(spec["levels"], 16)
    if slope <= 0 or any(w <= 0 for _, w in levels):
        raise ValueError("slope and weights must be positive")
    if len(samples) < 2:
        raise ValueError("provide at least two samples")
    for i, ((t, a), (u, b)) in enumerate(adjacent(samples)):
        if u <= t or abs(a - b) > slope * (u - t):
            raise ValueError(f"sample pair {i},{i + 1} violates ordering or slope")
    return samples, slope, levels


def adjacent(points):
    return zip(points, points[1:], strict=False)


def envelope(points, slope, sign):
    """Meet the two feasible boundary rays in every gap."""
    curve = points[:1]
    for (t, a), (u, b) in adjacent(points):
        x = (t + u + sign * (b - a) / slope) / 2
        if t < x < u:
            curve.append((x, a + sign * slope * (x - t)))
        curve.append((u, b))
    return curve


def duration(curve, level):
    total = Q(0)
    for (t, a), (u, b) in adjacent(curve):
        lo, hi = sorted((a, b))
        if lo > level:
            total += u - t
        elif hi > level:
            total += (u - t) * (hi - level) / (hi - lo)
    return total


def envelope_durations(curve, slope, levels):
    """Every segment moves at speed slope. Integrate in the height domain."""
    # Half-integer extrema are common in integer telemetry. Defer division
    # until the end of each integral, keeping all intermediate lengths exact.
    if any(y.denominator > 2 for _, y in curve) or any(
        z.denominator > 2 for z, _ in levels
    ):
        return [duration(curve, z) for z, _ in levels]
    heights = [int(2 * y) for _, y in curve]
    segments = [sorted(pair) for pair in adjacent(heights)]
    times = []
    for z, _ in levels:
        level = int(2 * z)
        total = sum(hi - max(level, lo) for lo, hi in segments if hi > level)
        times.append(Q(total, 2 * slope))
    return times


def summarize(points, slope, levels):
    def measure(sign):
        curve = envelope(points, slope, sign)
        times = envelope_durations(curve, slope, levels)
        return {
            "waveform": curve,
            "durations": times,
            "exposure": sum(
                value * weight for value, (_, weight) in zip(times, levels, strict=True)
            ),
        }

    low, high = measure(-1), measure(1)
    return {
        "minimum": low,
        "maximum": high,
        "width": high["exposure"] - low["exposure"],
    }


def uncertainty(d, a, b, slope, levels):
    return Q(
        sum(w * max(0, d * slope - abs(a - z) - abs(b - z)) for z, w in levels), slope
    )


def worst_reply(left, right, x, slope, levels):
    """Maximize remaining uncertainty over the entire real response interval."""
    t, a = left
    u, b = right
    low = max(a - slope * (x - t), b - slope * (u - x))
    high = min(a + slope * (x - t), b + slope * (u - x))
    # Each weighted term is a tent in y. Sum derivative jumps before
    # integrating so coincident thresholds and shoulders contribute once.
    # Accumulate slope times uncertainty to avoid division per event.
    changes = defaultdict(int)
    changes[low] = changes[high] = 0
    for z, weight in levels:
        rate = weight
        for d, v in [(x - t, a), (u - x, b)]:
            radius = slope * d - abs(v - z)
            if radius > 0:
                changes[z - radius] += rate
                changes[z] -= 2 * rate
                changes[z + radius] += rate

    # Start at the first event, even if it precedes the legal interval.
    # Outside all tents both the value and its derivative vanish.
    previous = min(changes)
    residual = derivative = 0
    remaining, reply = 0, low
    for y, jump in sorted(changes.items()):
        if y > high:
            break
        residual += derivative * (y - previous)
        if y >= low and residual >= remaining:
            remaining, reply = residual, y
        derivative += jump
        previous = y
    return {
        "time": Q(x),
        "feasible": [Q(low), Q(high)],
        "worst_reply": Q(reply),
        "guaranteed_gain": uncertainty(u - t, a, b, slope, levels)
        - Q(remaining, slope),
    }


def analyze(spec):
    points, slope, levels = read(spec)
    result = summarize(points, slope, levels)
    if "candidates" not in spec:
        return result
    candidates = spec["candidates"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 64:
        raise ValueError("provide 1..64 candidate times")
    options = []
    times = sorted(set(map(rational, candidates)))
    # Keep original rationals for the final waveform and CLI types. When
    # possible, use integer arithmetic for all intermediate sweep events.
    axes = [*times, slope, *(x for pair in points + levels for x in pair)]
    if all(v.denominator == 1 for v in axes):
        scan = [(int(t), int(v)) for t, v in points]
        thresholds = [(int(z), int(w)) for z, w in levels]
        speed = int(slope)
        times = list(map(int, times))
    else:
        scan, thresholds, speed = points, levels, slope
    for x in times:
        gap = next(
            ((left, right) for left, right in adjacent(scan) if left[0] < x < right[0]),
            None,
        )
        if gap is None:
            raise ValueError(
                "each query must fall strictly between consecutive measurements"
            )
        options.append(worst_reply(*gap, x, speed, thresholds))
    best = max(options, key=lambda r: r["guaranteed_gain"])
    witness = summarize(
        sorted([*points, (best["time"], best["worst_reply"])]), slope, levels
    )
    if witness["width"] != result["width"] - best["guaranteed_gain"]:
        raise RuntimeError("the recommended reply did not reproduce the claimed bound")
    result.update(
        {
            "options": options,
            "recommended_time": best["time"],
            "worst_remaining": witness,
        }
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="demo or path to JSON")
    arg = parser.parse_args().input
    try:
        data = json.loads(
            (EXAMPLE if arg == "demo" else Path(arg)).read_text(), parse_float=str
        )
        print(json.dumps(analyze(data), default=str, indent=2))
    except (ValueError, TypeError, OSError, KeyError) as err:
        parser.error(str(err))
