"""Sharp time-above-threshold bounds for an irregular, slope-limited trace."""

import argparse
import json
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


def summarize(points, slope, levels):
    def measure(sign):
        curve = envelope(points, slope, sign)
        times = [duration(curve, level) for level, _ in levels]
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


def analyze(spec):
    return summarize(*read(spec))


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
