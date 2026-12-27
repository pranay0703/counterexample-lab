import unittest
from copy import deepcopy
from random import Random

from cutledger import DEMO, analyze, tradeoffs, verify


class Repairs(unittest.TestCase):
    def test_frontier_and_conflict(self):
        report = analyze(DEMO)
        self.assertEqual(
            report["frontier"],
            [
                {"cut": 1, "commits_behind": 1, "cost": 2, "recopy": ["draft"]},
                {"cut": 2, "commits_behind": 0, "cost": 3, "recopy": ["review"]},
            ],
        )
        self.assertEqual(
            verify(DEMO, report)["compatible_after_omitting"],
            {"draft": [1], "review": [2], "live": [0]},
        )

    def test_corrupt_report(self):
        for field in ["frontier", "minimum_conflict", "matches", "possible_cuts"]:
            report = analyze(DEMO)
            report[field] = False
            with self.assertRaisesRegex(ValueError, "report differs"):
                verify(DEMO, report)
        report = analyze(DEMO)
        report["repair"]["statements"][0]["sql"] = "THIS IS NOT SQL"
        with self.assertRaisesRegex(ValueError, "report differs"):
            verify(DEMO, report)

    def test_consistent_export_still_has_fresher_choice(self):
        spec = deepcopy(DEMO)
        spec["tables"]["live"]["copied"] = [[1, 0]]
        result = analyze(spec)
        self.assertEqual(result["possible_cuts"], [0])
        self.assertEqual(result["frontier"][0]["cost"], 0)
        self.assertEqual(result["frontier"][-1]["cut"], 2)
        self.assertEqual(verify(spec, result)["compatible_after_omitting"], {})

    def test_for_every_freshness_requirement(self):
        rng = Random(133)
        cuts = range(12)
        for _ in range(100):
            matches = {str(i): rng.randrange(1 << len(cuts)) for i in range(6)}
            costs = {k: rng.randint(1, 9) for k in matches}
            curve = tradeoffs(matches, costs, cuts)
            for bound in cuts:
                choice = next(p for p in curve if p["cut"] >= bound)
                expected = min(
                    (sum(costs[k] for k in matches if not matches[k] >> i & 1), -i)
                    for i in cuts
                    if i >= bound
                )
                self.assertEqual((choice["cost"], -choice["cut"]), expected)
