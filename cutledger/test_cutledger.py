import sqlite3
import unittest
from copy import deepcopy
from itertools import combinations

from cutledger import DEMO, analyze, bag


class CutTests(unittest.TestCase):
    def test_pairwise_is_insufficient(self):
        out = analyze(DEMO)
        self.assertEqual(out["possible_cuts"], [])
        self.assertEqual(out["matches"]["draft"], [0, 2])
        for pair in combinations(out["matches"].values(), 2):
            self.assertTrue(set(pair[0]) & set(pair[1]))
        self.assertEqual(out["minimum_conflict"], ["draft", "live", "review"])
        repair = out["repair"]
        self.assertEqual(
            (repair["cut"], repair["cost"], repair["recopy"]), (1, 2, ["draft"])
        )
        self.assertTrue(repair["verified"])

    def test_atomic_only_and_latest_tie(self):
        spec = deepcopy(DEMO)
        for t in spec["tables"].values():
            t["cost"] = 1
        spec["transactions"][0].reverse()  # Intermediate state is exactly the export.
        out = analyze(spec)
        self.assertEqual(out["possible_cuts"], [])
        self.assertEqual(out["repair"]["cut"], 2)

    def test_no_invented_timestamp(self):
        spec = deepcopy(DEMO)
        spec["tables"] = {"draft": spec["tables"]["draft"]}
        spec["transactions"] = [
            [txn[-1] if i else txn[0]] for i, txn in enumerate(spec["transactions"])
        ]
        out = analyze(spec)
        self.assertEqual(out["possible_cuts"], [0, 2])
        self.assertEqual(out["repair"]["statements"], [])

    def test_never_observed_and_sql_quoting(self):
        data = [[None, "Mark's\x00café"], [1.25, "';--"], [1.25, "';--"]]
        table = {"columns": ["x", "y"], "initial": data, "copied": data[:-1]}
        out = analyze({"tables": {"select": table}, "transactions": []})
        self.assertEqual(out["matches"]["select"], [])
        self.assertEqual(out["minimum_conflict"], ["select"])
        self.assertTrue(out["repair"]["verified"])
        self.assertEqual(len(out["repair"]["statements"]), 4)

    def test_subnormal_and_high_precision_reals(self):
        values = [[2.51440608216108e-234], [-4.051560533823939e-214], [5e-324]]
        table = {"columns": ["x"], "initial": values, "copied": []}
        result = analyze({"tables": {"t": table}, "transactions": []})
        patch = result["repair"]["statements"]
        self.assertEqual([stmt["params"] for stmt in patch[1:]], values)
        self.assertTrue(result["repair"]["verified"])

    def test_typed_bags(self):
        self.assertNotEqual(bag([[1]]), bag([[1.0]]))
        self.assertNotEqual(bag([[1]]), bag([["1"]]))
        self.assertEqual(bag([[1], [2]]), bag([[2], [1]]))

    def test_invalid_input(self):
        for sql in [
            "COMMIT",
            "UPDATE draft SET active=random()",
            "UPDATE draft SET id=1; DROP TABLE draft",
        ]:
            with self.subTest(sql=sql), self.assertRaises((ValueError, sqlite3.Error)):
                analyze({**DEMO, "transactions": [[sql]]})
        for cost in [0, -1, 0.1, True]:
            spec = deepcopy(DEMO)
            spec["tables"]["draft"]["cost"] = cost
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                analyze(spec)


if __name__ == "__main__":
    unittest.main()
