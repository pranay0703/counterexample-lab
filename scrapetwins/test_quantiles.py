import unittest
from collections import defaultdict
from itertools import combinations_with_replacement, product

from quantiles import bounds
from test_observed import readings


class QuantileTests(unittest.TestCase):
    def test_all_two_window_histories(self):
        choices = list(combinations_with_replacement(range(6), 2))
        for buckets in ([], [0, 2], [1, 3], [0, 1, 2, 3, 4]):
            groups = defaultdict(list)
            for first, last in product(choices, repeat=2):
                rows = (
                    tuple(readings(first, buckets)),
                    tuple(readings(first + last, buckets)),
                )
                groups[rows].append(sorted(first + last))
            for rows, possibilities in groups.items():
                spec = {
                    "buckets": buckets,
                    "maximum": 5,
                    "slow_above": 2,
                    "rows": list(map(list, rows)),
                }
                actual = bounds(spec, [1, 25, 26, 50, 75, 99, 100])
                for r in actual:
                    values = [p[r["rank"] - 1] for p in possibilities]
                    self.assertEqual(
                        (r["minimum"], r["maximum"]), (min(values), max(values))
                    )

    def test_invalid_and_empty_inputs(self):
        spec = {"buckets": [], "maximum": 4, "slow_above": 1, "rows": [[3, 5]]}
        for request in [[], [True], [0], [101]]:
            with self.assertRaises(ValueError):
                bounds(spec, request)
        for bad in ([[0, 0]], [[1, 0], [2, 8]]):
            with self.assertRaises(ValueError):
                bounds(spec | {"rows": bad}, [99])

    def test_rank_with_empty_buckets_and_large_range(self):
        spec = {
            "buckets": [0, 1],
            "maximum": 10**9,
            "slow_above": 5,
            "rows": [[1, 222222222, 0, 0]],
        }
        self.assertEqual(
            bounds(spec, [99]),
            [{"percentile": 99, "rank": 1, "minimum": 222222222, "maximum": 222222222}],
        )
