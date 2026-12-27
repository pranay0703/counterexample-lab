import json
import unittest
from itertools import combinations
from pathlib import Path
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


class AuditTests(unittest.TestCase):
    def test_which_rows_instead_of_which_trees(self):
        rows = json.loads(Path(__file__).with_name("contradiction.json").read_text())
        r = diagnose(rows, repair=True)
        p = r["audit_probe"]
        self.assertEqual([g["discard"] for g in r["minimum_repairs"]], [[0], [2], [3]])

        def score(x):
            sizes = []
            for answer in [0, 1]:
                survivors = {
                    i for i, t in r["repair_trees"].items() if evaluate(t, x) == answer
                }
                sizes.append(
                    (
                        sum(
                            not survivors.isdisjoint(group["tree_ids"])
                            for group in r["minimum_repairs"]
                        ),
                        len(survivors),
                    )
                )
            return tuple(map(max, zip(*sizes, strict=True)))

        options = set(map(score, probes(5)))
        self.assertEqual(min(options), (2, 7))
        self.assertIn((3, 6), options)
        self.assertEqual(score(p["x"]), (p["worst_repairs"], p["worst_trees"]))
        for answer, groups in p["by_answer"].items():
            for j, ids in groups.items():
                for i in ids:
                    self.assertIn(i, r["minimum_repairs"][j]["tree_ids"])
                    self.assertEqual(
                        evaluate(r["repair_trees"][i], p["x"]).hex(), answer
                    )

    def test_no_follow_up_possible(self):
        self.assertIsNone(
            diagnose([{"x": [1, 1], "sum": 3}], repair=True)["audit_probe"]
        )
