import json
import math
import unittest
from copy import deepcopy

from measure import compare
from test_measure import demo

from query_rehearsal import reduce_fixture, rejection, replay, subset


class ReductionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = reduce_fixture(demo())

    def test_cardinality_and_audit(self):
        r = self.report
        self.assertGreater(r["kept_rows"], 3)
        self.assertLess(r["kept_rows"], 10)
        for row in r["audit"][:-1]:
            self.assertEqual(sum(row["excluded"].values()), math.comb(10, row["size"]))
        self.assertGreater(sum(row["excluded"]["delta"] for row in r["audit"]), 0)
        self.assertEqual(
            r["reduced"]["candidate"]["answer"], r["original"]["baseline"]["answer"]
        )
        for c in ("baseline", "candidate"):
            self.assertEqual(r["original"][c]["plan"], r["reduced"][c]["plan"])
        self.assertGreaterEqual(r["delta"], 10)

    def test_saved_fixture(self):
        r = json.loads(json.dumps(self.report))
        self.assertEqual(replay(r)["status"], "reproduced")
        r["reduced"]["delta"] += 1
        with self.assertRaisesRegex(ValueError, "measurements changed"):
            replay(r)
        r["sqlite_version"] = "0"
        with self.assertRaisesRegex(ValueError, "version mismatch"):
            replay(r)

    def test_no_regression(self):
        with self.assertRaisesRegex(ValueError, "delta"):
            reduce_fixture(demo() | {"baseline": []})

    def test_plan_drift(self):
        original = compare(demo())
        for config in ("baseline", "candidate"):
            changed = deepcopy(original)
            changed[config]["plan"] = []
            self.assertEqual(rejection(changed, original, 10), config + "_plan")

    def test_rows_from_distinct_tables(self):
        data = demo()
        data["tables"]["other"] = {"columns": ["item"], "rows": [[1], [2]]}
        smaller = subset(data, [("other", 1), ("listings", 0)])
        self.assertEqual(smaller["tables"]["other"]["rows"], [[2]])
        self.assertEqual(smaller["tables"]["listings"]["rows"], [["book", 9]])
