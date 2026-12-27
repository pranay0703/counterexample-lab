import unittest
from itertools import product

from skewproof import DEMO, simulate, solve


class RetryTests(unittest.TestCase):
    def test_witness(self):
        r = solve(DEMO)
        self.assertEqual(r["jobs"], (1, 2))
        self.assertEqual(r["failure"]["remaining"], [0, 1])
        self.assertTrue(r["failure"]["locked"])
        self.assertTrue(all(c["score"][0] == 0 for c in r["isolated"]))
        self.assertEqual(r["best_worst_case"]["delays"], (2, 1))
        self.assertEqual(r["best_worst_case"]["score"], (0, 9, 8))
        self.assertEqual(len(r["audit"]), 25)

    def test_tick_oracle(self):
        # Independent, tick-driven simulation of every demo candidate.
        for delays in product(range(5), repeat=2):
            for starts in product(range(2), repeat=2):
                waiting = [1, 2]
                countdown = list(starts)
                tries = [0, 0]
                attempts = 0
                last = 0
                for tick in range(19):
                    if tick % 4 == 0:
                        slots = 1
                    for i in (0, 1):
                        if waiting[i] and countdown[i] == 0 and tries[i] < 5:
                            attempts += 1
                            last = tick
                            if slots:
                                slots -= 1
                                waiting[i] -= 1
                                tries[i] = 0
                                countdown[i] = 1
                            else:
                                tries[i] += 1
                                countdown[i] = 1 + delays[i]
                        countdown[i] -= 1
                r = simulate(DEMO, (1, 2), starts, delays)
                self.assertEqual(
                    r["score"], (sum(waiting), 19 if any(waiting) else last, attempts)
                )

    def test_no_failure(self):
        self.assertIsNone(solve(DEMO | {"window": 1, "capacity": 2})["failure"])

    def test_infeasible(self):
        self.assertFalse(solve(DEMO | {"max_delay": 0})["robust"])

    def test_isolation_required(self):
        self.assertIsNone(solve(DEMO | {"deadline": 2})["failure"])

    def test_positive_intervals(self):
        with self.assertRaises(ValueError):
            solve(DEMO | {"retry": [0]})
