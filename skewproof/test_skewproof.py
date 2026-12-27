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

    def test_latency_load_tradeoff(self):
        report = solve(DEMO)
        self.assertEqual(
            [
                (g["finish_by"], g["attempts_at_most"], g["delays"])
                for g in report["guarantees"]
            ],
            [(9, 8, (2, 1)), (10, 6, (2, 3))],
        )
        self.assertEqual(solve(DEMO | {"max_delay": 0})["guarantees"], [])

    def test_distinct_adversaries(self):
        policy = DEMO | {"window": 3, "retry": [1] * 6}
        report = solve(policy)
        guarantee = next(g for g in report["guarantees"] if g["delays"] == (1, 2))
        runs = [
            simulate(policy, report["jobs"], guarantee[k], (1, 2))
            for k in ("latest_starts", "busiest_starts")
        ]
        self.assertEqual(runs[0]["score"], (0, 11, 8))
        self.assertLess(runs[1]["score"][1], 11)
        self.assertEqual(runs[1]["score"][2], 9)
        self.assertEqual(guarantee["attempts_at_most"], 9)

    def test_exhaustive_pareto_filter(self):
        for skew in (1, 2, 3):
            policy = DEMO | {"skew": skew}
            report = solve(policy)
            costs = {}
            for delays in product(range(5), repeat=2):
                values = [
                    simulate(policy, report["jobs"], start, delays)["score"]
                    for start in product(range(skew + 1), repeat=2)
                ]
                if not any(v[0] for v in values):
                    costs[delays] = max(v[1] for v in values), max(v[2] for v in values)
            # Pairwise dominance is separate from the solver's sorted scan.
            frontier = {
                (t, a)
                for t, a in costs.values()
                if not any(
                    (u < t and b <= a) or (u <= t and b < a) for u, b in costs.values()
                )
            }
            expected = sorted(
                (t, a, min(d for d in costs if costs[d] == (t, a))) for t, a in frontier
            )
            actual = [
                (g["finish_by"], g["attempts_at_most"], g["delays"])
                for g in report["guarantees"]
            ]
            self.assertEqual(actual, expected)
