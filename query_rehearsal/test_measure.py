import json
import unittest
from pathlib import Path
from unittest.mock import patch

from measure import compare, tagged


def demo():
    return json.loads(Path(__file__).with_name("listing.json").read_text())


class ComparisonTests(unittest.TestCase):
    def test_duplicate_types(self):
        r = compare(demo())
        expected = [(("integer", "9"),), (("integer", "9"),), (("text", "9"),)]
        self.assertEqual(r["candidate"]["answer"], expected)
        self.assertEqual(r["baseline"]["answer"], expected)
        self.assertNotEqual(r["baseline"]["plan"], r["candidate"]["plan"])
        self.assertGreaterEqual(r["delta"], 10)

    def test_all_classes(self):
        data = demo()
        data["tables"]["listings"]["rows"] = [
            ["book", v] for v in [None, 1, 1.0, "1", {"blob": "31"}]
        ]
        r = compare(data)
        self.assertEqual(r["candidate"]["answer"], r["baseline"]["answer"])
        self.assertEqual(len(set(r["candidate"]["answer"])), 5)
        self.assertNotEqual(tagged(0.0), tagged(-0.0))

    def test_repetition_required(self):
        with (
            patch("measure.measure", side_effect=[{"steps": 1}, {"steps": 2}]),
            self.assertRaisesRegex(ValueError, "unstable"),
        ):
            compare(demo())

    def test_invalid_inputs(self):
        for update in [
            {"query": "DELETE FROM listings"},
            {"min_step_delta": True},
            {"baseline": [{"table": "listings", "columns": ["missing"]}]},
        ]:
            with self.assertRaises(ValueError):
                compare(demo() | update)
