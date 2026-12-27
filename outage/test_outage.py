import itertools
import random
import unittest
from collections import Counter

from outage import Budget, enumerate_paths, solve, suffix_bounds


def brute(spec):
    counts = Counter()
    locations = {}
    for path in itertools.product(range(spec["ceiling"] + 1), repeat=spec["ticks"]):
        if any(
            abs(path[i] - path[i - 1]) > spec["max_change"] for i in range(1, len(path))
        ):
            continue
        if any(int(sum(path[a:b]) / (b - a) + 0.5) != m for a, b, m in spec["means"]):
            continue
        word = "".join("X" if v <= spec["offline_at_most"] else "." for v in path)
        peak = max(map(len, word.split(".")))
        counts[peak] += 1
        locations.setdefault(peak, set()).update(
            i for i in range(len(word)) if peak and word.startswith("X" * peak, i)
        )
    return counts, locations


def model(**kw):
    return {
        "ticks": 6,
        "ceiling": 2,
        "max_change": 1,
        "offline_at_most": 0,
        "means": [],
    } | kw


class Bounds(unittest.TestCase):
    def test_random(self):
        rng = random.Random(734)
        for _ in range(45):
            windows = []
            for _ in range(rng.randrange(4)):
                a, b = sorted(rng.sample(range(7), 2))
                windows.append([a, b, rng.randrange(3)])
            spec = model(means=windows, offline_at_most=rng.randrange(3))
            counts, starts = brute(spec)
            r = solve(spec)
            self.assertEqual(r["histories"], sum(counts.values()))
            if counts:
                self.assertEqual(r["by_longest_run"], dict(counts))
                for label, k in [("minimum", min(counts)), ("maximum", max(counts))]:
                    self.assertEqual(r[label]["ticks"], k)
                    self.assertEqual(r[label]["possible_starts"], sorted(starts[k]))

    def test_counts_do_not_overflow(self):
        self.assertEqual(solve(model(ticks=40, max_change=2))["histories"], 3**40)

    def test_single_value(self):
        r = solve(model(max_change=0, means=[[0, 6, 0]]))
        self.assertEqual(r["minimum"]["ticks"], 6)
        self.assertEqual(r["maximum"]["possible_starts"], [0])

    def test_validate(self):
        for report in [[0, 0, 1], [0, 4, True], [0, 7, 1]]:
            with self.assertRaises(ValueError):
                solve(model(means=[report]))


class Contradictions(unittest.TestCase):
    def test_three_way(self):
        spec = model(ticks=2, means=[[0, 1, 0], [1, 2, 0], [0, 2, 1]])
        r = solve(spec)
        self.assertEqual(r["minimum_conflict"], [0, 1, 2])
        for omitted, path in r["drop_examples"].items():
            self.assertEqual(
                [
                    i
                    for i, (a, b, m) in enumerate(spec["means"])
                    if int(sum(path[a:b]) / (b - a) + 0.5) != m
                ],
                [omitted],
            )

    def test_global_minimum_beats_first_irreducible_conflict(self):
        r = solve(
            model(
                ticks=3, means=[[0, 1, 0], [1, 2, 0], [0, 2, 1], [2, 3, 0], [2, 3, 1]]
            )
        )
        self.assertEqual(r["minimum_conflict"], [3, 4])

    def test_slope_alone_prevents_transition(self):
        r = solve(model(means=[[0, 1, 2], [1, 2, 0]]))
        self.assertEqual(r["minimum_conflict"], [0, 1])


class ReachableMeans(unittest.TestCase):
    def test_exact_extreme_completions(self):
        for change in range(4):
            table = suffix_bounds(6, 3, change)
            for start, by_length in enumerate(table):
                for k, bounds in enumerate(by_length):
                    sums = [
                        sum(values)
                        for values in itertools.product(range(4), repeat=k)
                        if all(
                            abs(a - b) <= change
                            for a, b in itertools.pairwise((start, *values))
                        )
                    ]
                    self.assertEqual(bounds, (min(sums), max(sums)))

    def test_incompatible_means_pruned_before_first_tick(self):
        # Even the maximum ramp from 0 cannot reach 14 in ten ticks.
        # Mirroring the signal tests pruning against the upper bound too.
        for start, target in [(0, 14), (15, 1)]:
            limit = Budget(16)
            layer = enumerate_paths(
                10, 15, 1, 0, [[0, 1, start], [0, 10, target]], limit
            )
            self.assertEqual(layer, {})
            self.assertEqual(limit.left, 16)

    def test_rounding_at_only_reachable_half(self):
        result = solve(model(ticks=2, means=[[0, 1, 0], [0, 2, 1]]))
        self.assertEqual(result["histories"], 1)
        self.assertEqual(result["minimum"]["example"], [0, 1])


class Domains(unittest.TestCase):
    def test_every_admissible_trajectory_retained(self):
        from outage import feasible_values

        rng = random.Random(580)
        for _ in range(60):
            mean = []
            for _ in range(rng.randrange(1, 5)):
                i, j = sorted(rng.sample(range(6), 2))
                mean.append((i, j, rng.randrange(3)))
            domains = feasible_values(5, 2, 1, mean, suffix_bounds(5, 2, 1))
            for values in itertools.product(range(3), repeat=5):
                if any(abs(x - y) > 1 for x, y in itertools.pairwise(values)):
                    continue
                if all(int(sum(values[i:j]) / (j - i) + 0.5) == m for i, j, m in mean):
                    self.assertIsNotNone(domains)
                    for (low, high), value in zip(domains, values, strict=True):
                        self.assertTrue(low <= value <= high)

    def test_late_report_changes_earlier_tick(self):
        from outage import feasible_values

        bounds = suffix_bounds(5, 9, 1)
        self.assertEqual(
            feasible_values(5, 9, 1, [(4, 5, 9)], bounds),
            [(5, 9), (6, 9), (7, 9), (8, 9), (9, 9)],
        )
        self.assertIsNone(feasible_values(5, 9, 1, [(4, 5, 9), (0, 1, 0)], bounds))
