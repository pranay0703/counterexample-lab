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


class FullReports(unittest.TestCase):
    def test_differential(self):
        from scrapetwins import analyze

        rng = Random(911)
        for _ in range(80):
            n = rng.randint(1, 5)
            indexes = list(range(1, n + 1))
            rng.shuffle(indexes)
            cut = rng.randint(1, n)
            spec = DEMO | {
                "ticks": n,
                "reset_before": rng.sample(indexes, rng.randrange(n + 1)),
                "scrapes": indexes[:cut],
                "extra_scrapes": indexes[cut:],
                "latencies": rng.sample(range(1, 7), rng.randint(1, 3)),
                "slow_above": rng.randrange(6),
                "max_slow": rng.randrange(n + 1),
            }
            self.assertEqual(analyze(spec), analyze(spec, engine="exhaustive"), spec)

    def test_disabled_reference_on_large_inputs(self):
        from scrapetwins import analyze

        with self.assertRaises(ValueError):
            analyze(DEMO | {"ticks": 12}, engine="exhaustive")
        self.assertEqual(analyze(DEMO | {"ticks": 12})["histories"], 5**12)

    def test_stress(self):
        import json
        from pathlib import Path

        from scrapetwins import analyze

        spec = json.loads(Path(__file__).with_name("stress.json").read_text())
        result = analyze(spec, stats=True)
        self.assertEqual(result["histories"], 5**48)
        self.assertEqual(len(result["frontier"]), 1)
        plan = result["frontier"][0]
        self.assertEqual(plan["buckets"], [2, 5])
        self.assertEqual(plan["scrapes"], list(range(6, 49, 6)))
        self.assertTrue(all(o["witness"] for o in plan["drop_tests"]))


class RequiredScrapes(unittest.TestCase):
    def test_hidden_request_proof(self):
        from scrapetwins import schedules

        spec = DEMO | {
            "ticks": 5,
            "max_slow": 4,
            "reset_before": [1, 2, 4],
            "scrapes": [2],
            "extra_scrapes": [1, 3, 4, 5],
        }
        self.assertEqual(list(schedules(spec, True)), [[1, 3, 5], [1, 3, 4, 5]])
        # At k=n-1, one unobserved tick can still flip the verdict.
        for omitted in (1, 3, 5):
            model = Blocks(spec)
            times = sorted({1, 2, 3, 4, 5} - {omitted})
            self.assertIsNotNone(model.find(times, [1, 2, 3, 6]))

    def test_constant_verdict(self):
        from scrapetwins import analyze

        for spec in (DEMO | {"slow_above": 6}, DEMO | {"max_slow": 4}):
            r = analyze(spec)
            self.assertEqual(r, analyze(spec, engine="exhaustive"))
            self.assertEqual(r["frontier"][0]["scrapes"], [4])

    def test_nonterminal_last_scrape(self):
        from scrapetwins import analyze

        data = DEMO | {"scrapes": [2], "extra_scrapes": [1, 3]}
        r = analyze(data)
        self.assertFalse(r["frontier"])
        self.assertEqual(r, analyze(data, engine="exhaustive"))
