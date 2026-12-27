"""Exact paired-history search by increments between counter observations."""

from dataclasses import dataclass
from itertools import combinations_with_replacement, product
from math import comb


@dataclass
class Work:
    """One budget covers all plans, including their deletion witnesses."""

    histograms: int = 0
    pairs: int = 0
    joins: int = 0
    block_tables: int = 0

    def reserve(self, size):
        if size > 40_000 or self.histograms + size > 250_000:
            raise ValueError(
                "histogram budget exceeded, shorten the gaps or reduce the alphabet"
            )
        self.histograms += size

    def spend(self, pairs=0, joins=0):
        self.pairs += pairs
        self.joins += joins
        if self.pairs + self.joins > 2_000_000:
            raise ValueError(
                "paired search budget exceeded, reduce the number of candidate instruments"
            )


def segments(n, resets, scrapes):
    """Yield (length, observed) for each independent span of requests."""
    start = 1
    for tick in range(1, n + 1):
        if tick in resets and start < tick:
            yield tick - start, False
            start = tick
        if tick in scrapes:
            yield tick + 1 - start, True
            start = tick + 1
    if start <= n:
        yield n + 1 - start, False


def keep(table, key, candidate):
    if key not in table or candidate < table[key]:
        table[key] = candidate


class Blocks:
    """Each block table retains the cheapest pair per pair of slow counts."""

    def __init__(self, spec):
        self.n = spec["ticks"]
        self.alphabet = tuple(sorted(spec["latencies"]))
        self.slow = spec["slow_above"]
        self.limit = spec["max_slow"]
        self.resets = set(spec["reset_before"])
        self.work = Work()
        self.tables = {}

    def observed(self, length, buckets):
        # All permutations have the same increment. Choose the lexicographically
        # first history by sorting the requests and putting the idle ticks first.
        self.work.reserve(comb(length + len(self.alphabet), length))
        groups = {}
        for h in combinations_with_replacement((0, *self.alphabet), length):
            size = length - h.count(0)
            row = (size, sum(h), *(sum(0 < v <= b for v in h) for b in buckets))
            group = groups.setdefault(row, {})
            group.setdefault(sum(v > self.slow for v in h), h)
        result = {}
        for row, group in groups.items():
            self.work.spend(pairs=len(group) ** 2)
            for (a, left), (b, right) in product(group.items(), repeat=2):
                if a <= self.limit:
                    keep(result, (a, min(b, self.limit + 1)), (2 * row[0], left, right))
        return result

    def table(self, length, observed, buckets):
        key = (length, tuple(buckets) if observed else None)
        if key not in self.tables:
            if observed:
                local = self.observed(length, buckets)
            else:
                # No counter sees this span. An idle passing side dominates
                # every other choice, and only slow requests help the failing side.
                slow = min(v for v in self.alphabet if v > self.slow)
                local = {
                    (0, k): (k, (0,) * length, (0,) * (length - k) + (slow,) * k)
                    for k in range(min(self.limit + 1, length) + 1)
                }
            self.tables[key] = local
            self.work.block_tables += 1
        return self.tables[key]

    def find(self, scrapes, buckets):
        if self.limit >= self.n or self.alphabet[-1] <= self.slow:
            return None
        current = {(0, 0): (0, (), ())}
        cap = self.limit + 1
        for length, observed in segments(self.n, self.resets, set(scrapes)):
            choices = self.table(length, observed, buckets)
            following = {}
            self.work.spend(joins=len(current) * len(choices))
            for (a, b), (cost, left, right) in current.items():
                for (c, d), (extra, x, y) in choices.items():
                    if a + c < cap:
                        keep(
                            following,
                            (a + c, min(b + d, cap)),
                            (cost + extra, left + x, right + y),
                        )
            current = following
        return min((pair for (_, b), pair in current.items() if b == cap), default=None)
