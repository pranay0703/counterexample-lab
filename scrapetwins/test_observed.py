import unittest
from collections import defaultdict
from itertools import combinations_with_replacement

from observed import analyze, replay


def readings(values, buckets):
    return [len(values), sum(values), *[sum(x <= b for x in values) for b in buckets]]


class ObservedTests(unittest.TestCase):
    def test_all_small_histograms(self):
        for buckets in [[], [0, 2], [1, 3], [0, 1, 2, 3, 4]]:
            groups = defaultdict(list)
            for h in combinations_with_replacement(range(6), 4):
                groups[tuple(readings(h, buckets))].append(h)
            for threshold in range(6):
                for row, possibilities in groups.items():
                    spec = {
                        "buckets": buckets,
                        "slow_above": threshold,
                        "maximum": 5,
                        "rows": [list(row)],
                    }
                    r = analyze(spec)
                    values = [sum(x > threshold for x in h) for h in possibilities]
                    self.assertEqual(
                        (r["min_slow"], r["max_slow"]), (min(values), max(values))
                    )
                    self.assertTrue(replay(spec, r))

    def test_multiple_windows_and_empty_scrape(self):
        spec = {
            "buckets": [4],
            "maximum": 5,
            "slow_above": 2,
            "rows": [[2, 4, 2], [2, 4, 2], [5, 13, 4]],
        }
        r = analyze(spec)
        self.assertEqual((r["min_slow"], r["max_slow"]), (1, 3))
        self.assertTrue(replay(spec, r))
        r["windows"][0]["min"][0][1] += 1
        with self.assertRaises(ValueError):
            replay(spec, r)

    def test_compact_witness(self):
        spec = {
            "buckets": [],
            "maximum": 1000,
            "slow_above": 3,
            "rows": [[10**6, 2000001]],
        }
        r = analyze(spec)
        self.assertEqual((r["min_slow"], r["max_slow"]), (0, 500000))
        self.assertTrue(replay(spec, r))
        self.assertLessEqual(len(r["windows"][0]["max"]), 4)

    def test_reject_impossible_readings(self):
        for rows in [
            [[2, 9, 2]],
            [[2, 3, 1], [1, 3, 1]],
            [[2, 3, 1], [3, 7, 3]],
            [[1, True, 1]],
            [[1, 0]],
        ]:
            with self.assertRaises(ValueError):
                analyze({"buckets": [2], "maximum": 5, "slow_above": 2, "rows": rows})

    def test_replay_requires_accurate_integer_summary(self):
        spec = {"buckets": [], "maximum": 4, "slow_above": 2, "rows": [[2, 4]]}
        r = analyze(spec)
        self.assertEqual((r["min_slow"], r["max_slow"]), (0, 1))
        for update in [
            {"requests": 3},
            {"requests": 2.0},
            {"min_slow": False},
            {"max_slow": True},
            # Even swapping both valid witnesses must not invert the bounds.
            {
                "min_slow": 1,
                "max_slow": 0,
                "windows": [{"min": w["max"], "max": w["min"]} for w in r["windows"]],
            },
        ]:
            with self.assertRaises(ValueError):
                replay(spec, r | update)
