"""Cross-check independent multi-mark stream counts with exact order statistics."""

import argparse
import json
import subprocess
from fractions import Fraction
from itertools import permutations
from math import comb, factorial, prod
from pathlib import Path
from tempfile import TemporaryDirectory

from cases import traces


def scenarios():
    """Vary chain lengths, marking convention and time bucket resolution."""
    uneven = list(permutations(range(2, 6)))
    uniform = [(n,) * 4 for n in range(2, 6)]
    source = traces(records=8)
    # Include smaller networks using a second projection of the same catalog.
    source = traces(records=5) | source
    for rounded in (False, True):
        for step in (10800, 14400):
            for lengths in uneven + uniform + [(8,) * 4]:
                nets = (
                    ("ak", "ci", "hv", "pr")
                    if max(lengths) <= 5
                    else ("ak", "ci", "us", "tx")
                )
                streams = {}
                for net, length in zip(nets, lengths, strict=True):
                    records = [row for row in source[net] if row[1] == "data"]
                    events = []
                    high = 0
                    for row in records[:length]:
                        high = max(high, row[2])
                        mark = high // step * step if rounded else high
                        events.extend([row, [row[0] + "#", "mark", mark]])
                    streams[net] = events
                yield {"ends": list(range(step, 86401, step)), "producers": streams}


def crossing_cdf(events, end):
    """Polynomial for P(the first mark reaching end has arrived by x)."""
    n = len(events)
    threshold = next(
        (j + 1 for j, e in enumerate(events) if e[1] == "mark" and e[2] >= end), n + 1
    )
    # Expand the binomial tail sum C(n,j) x^j (1-x)^(n-j).
    tail = [0] * (n + 1)
    for j in range(threshold, n + 1):
        for k in range(n - j + 1):
            tail[j + k] += comb(n, j) * comb(n - j, k) * (-1) ** k
    return tail


def late_fraction(streams, net, i, end):
    chain = streams[net]
    if not any(e[1] == "mark" and e[2] >= end for e in chain[:i]):
        return Fraction(0)
    coeff = [1]
    for source, other in streams.items():
        if source != net:
            cdf = crossing_cdf(other, end)
            result = [0] * (len(coeff) + len(other))
            for j, v in enumerate(cdf):
                for k, x in enumerate(coeff):
                    result[j + k] += v * x
            coeff = result
    # The tagged time X is the (i+1)th of n independent U[0,1] samples.
    # E[X^k] = C(i+k,k) / C(n+k,k). Integrate term by term.
    return sum(
        c * Fraction(comb(i + k, k), comb(len(chain) + k, k))
        for k, c in enumerate(coeff)
    )


def oracle(spec):
    streams = spec["producers"]
    sizes = list(map(len, streams.values()))
    orders = factorial(sum(sizes)) // prod(map(factorial, sizes))
    counts = {}
    for net, seq in streams.items():
        for i, row in enumerate(seq):
            if row[1] == "data":
                end = next(t for t in spec["ends"] if t > row[2])
                hits = orders * late_fraction(streams, net, i, end)
                if hits.denominator != 1 or not 0 <= hits <= orders:
                    raise ArithmeticError("order-statistic check failed")
                counts[row[0]] = int(hits)
    return orders, counts


def check(engine):
    records = positive = 0
    with TemporaryDirectory() as folder:
        path = Path(folder) / "events.json"
        for index, spec in enumerate(scenarios(), 1):
            path.write_text(json.dumps(spec))
            report = json.loads(
                subprocess.check_output([engine, "--marginals", path], timeout=10)
            )
            orders, counts = oracle(spec)
            if (report["schedules"], report["dropped_orders"]) != (orders, counts):
                raise RuntimeError(f"mismatch for scenario {index}")
            records += len(counts)
            positive += sum(bool(v) for v in counts.values())
    return {"scenarios": index, "counts": records, "positive": positive}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", required=True, type=Path)
    print(json.dumps(check(p.parse_args().engine.resolve())))
