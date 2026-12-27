import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from test_measure import demo

from query_rehearsal import compare, reduce_fixture, verify


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.source = demo()
        # A small source keeps exhaustive negative tests cheap across SQLite builds.
        self.source["tables"]["listings"]["rows"] = [
            ["book", 9],
            ["pen", 2],
            ["ink", 3],
            ["cup", 4],
        ]
        self.source["min_step_delta"] = 1
        self.report = json.loads(json.dumps(reduce_fixture(self.source)))

    def test_audit(self):
        result = verify(self.source, self.report)
        self.assertEqual(result["minimum_rows"], self.report["kept_rows"])
        count = sum(sum(row["excluded"].values()) for row in self.report["audit"])
        self.assertEqual(result["candidates_checked"], count + 1)

    def test_nonminimal_but_replayable(self):
        self.assertLess(self.report["kept_rows"], 4)
        self.report.update(
            fixture=self.source,
            reduced=compare(self.source),
            kept_rows=4,
            retained=[["listings", i] for i in range(4)],
        )
        with self.assertRaisesRegex(ValueError, "retained"):
            verify(self.source, self.report)

    def test_never_measure_sql_from_report(self):
        self.report["fixture"]["query"] = "SELECT 999"
        with patch("query_rehearsal.compare", wraps=compare) as measured:
            with self.assertRaisesRegex(ValueError, "fixture"):
                verify(self.source, self.report)
        self.assertTrue(
            all(
                c.args[0]["query"] == self.source["query"]
                for c in measured.call_args_list
            )
        )

    def test_editing_evidence(self):
        for field, value in [
            ("audit", []),
            ("original_rows", 4.0),
            ("original", {}),
            ("kept_rows", True),
            ("delta", -100),
            ("reduced", {}),
        ]:
            altered = deepcopy(self.report)
            altered[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(self.source, altered)

    def test_unknown_claims_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unexpected"):
            verify(self.source, self.report | {"works_on_every_build": True})
