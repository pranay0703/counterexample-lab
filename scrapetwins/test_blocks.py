import unittest
from itertools import product
from random import Random

from blocks import Blocks, segments

from scrapetwins import DEMO, collision


class Segments(unittest.TestCase):
    def test_reset_at_boundary(self):
        self.assertEqual(
            list(segments(8, {1, 3, 4, 7}, {2, 5})),
            [(2, True), (1, False), (2, True), (1, False), (2, False)],
        )

    def test_all_hidden_since_last_scrape(self):
        model = Blocks(DEMO | {"max_slow": 1})
        self.assertEqual(model.find([1], []), (2, (0, 0, 0, 0), (0, 0, 3, 3)))

    def test_sorted_tie(self):
        self.assertEqual(
            Blocks(DEMO).find([2, 4], [5]), (4, (0, 0, 2, 2), (0, 0, 1, 3))
        )

    def test_oracle(self):
        rng = Random(221)
        for _ in range(100):
            n = rng.randint(1, 5)
            alphabet = sorted(rng.sample(range(1, 7), rng.randint(1, 3)))
            ticks = list(range(1, n + 1))
            resets = set(rng.sample(ticks, rng.randint(0, n)))
            scrapes = rng.sample(ticks, rng.randint(1, n))
            buckets = rng.sample(range(1, 7), rng.randint(0, 3))
            threshold = rng.randrange(7)
            limit = rng.randrange(n + 1)
            searches = (
                (h, sum(v > threshold for v in h) > limit, sum(v > 0 for v in h))
                for h in product([0, *alphabet], repeat=n)
            )
            expected = collision(searches, resets, scrapes, buckets, minimize=True)
            model = Blocks(
                {
                    "ticks": n,
                    "latencies": alphabet,
                    "slow_above": threshold,
                    "max_slow": limit,
                    "reset_before": resets,
                }
            )
            self.assertEqual(
                model.find(scrapes, buckets),
                None
                if not expected
                else (
                    expected["requests"],
                    tuple(expected["pass"]),
                    tuple(expected["fail"]),
                ),
            )

    def test_cost_limit_before_enumeration(self):
        model = Blocks(DEMO | {"ticks": 64, "reset_before": []})
        with self.assertRaisesRegex(ValueError, "histogram budget"):
            model.find([64], [])
        self.assertEqual(model.work.histograms, 0)
