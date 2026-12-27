import unittest
from unittest.mock import patch

from measure import compare, summary


class BenchmarkTests(unittest.TestCase):
    def test_warmup_excluded_order_balanced(self):
        with patch(
            "measure.timed",
            side_effect=[(n, {"answer": 3}) for n in [500, 1000, 2, 12, 8, 3]],
        ) as stub:
            data = compare({"reference": ["ref"], "new": ["fast"]}, 2, lambda r: r)
        self.assertEqual(
            [c.args[0][0] for c in stub.call_args_list],
            ["ref", "fast", "fast", "ref", "ref", "fast"],
        )
        self.assertEqual(data["calls"]["reference"], summary([12, 8]))
        self.assertEqual(data["baseline_over_alternative"], 4.0)

    def test_reject_drift_after_warmup(self):
        with patch(
            "measure.timed", side_effect=[(1, {"n": 1})] * 3 + [(2, {"n": True})]
        ):
            with self.assertRaisesRegex(RuntimeError, "mismatched"):
                compare({"ref": [], "alt": []}, 2, lambda r: r)
