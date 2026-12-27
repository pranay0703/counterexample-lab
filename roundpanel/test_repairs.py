import unittest
from itertools import combinations
from random import Random

from roundpanel import DEMO, diagnose, evaluate, probes, trees


class RepairTests(unittest.TestCase):
    def test_multiplicity(self):
        x = [2**54, 1, -(2**54), 0]
        # Two copies of zero and a conflicting one. This order can only yield zero.
        r = diagnose([{"x": x, "sum": v} for v in (0, 0, 1)], repair=True)
        self.assertEqual(
            r["minimum_repairs"], [{"discard": [2], "tree_ids": list(range(5))}]
        )

    def test_zero_sign(self):
        r = diagnose([{"x": [-0.0, -0.0], "sum": 0.0}], repair=True)
        self.assertEqual(r["minimum_repairs"], [{"discard": [0], "tree_ids": [0]}])

    def test_consistent_unchanged(self):
        self.assertEqual(diagnose(DEMO), diagnose(DEMO, repair=True))

    def test_deletion_oracle(self):
        rng = Random(829)
        choices = list(probes(5))
        options = trees(0, 5)
        for _ in range(20):
            rows = [
                {"x": rng.choice(choices), "sum": rng.randrange(2)} for _ in range(6)
            ]
            expected = []
            for n in range(7):
                for dropped in combinations(range(6), n):
                    ids = [
                        i
                        for i, t in enumerate(options)
                        if all(
                            j in dropped or evaluate(t, r["x"]) == r["sum"]
                            for j, r in enumerate(rows)
                        )
                    ]
                    if ids:
                        expected.append({"discard": list(dropped), "tree_ids": ids})
                if expected:
                    break
            r = diagnose(rows, repair=True)
            if n:
                self.assertEqual(r["minimum_repairs"], expected)
            else:
                self.assertNotIn("minimum_repairs", r)
