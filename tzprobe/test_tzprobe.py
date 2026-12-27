import json
import unittest
from pathlib import Path

from tzprobe import fingerprint

HERE = Path(__file__).parent


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.panel = json.loads((HERE / "panel.json").read_text())

    def test_minimal(self):
        result = fingerprint(self.panel, HERE)
        self.assertEqual(result["chosen"], (0, 1, 2))
        self.assertEqual(result["indistinguishable"], [])
        self.assertEqual(result["pairs_separated"][3], [])
        for i in range(3):
            copy = self.panel.copy()
            copy["probes"] = [p for j, p in enumerate(self.panel["probes"]) if i != j]
            self.assertTrue(fingerprint(copy, HERE)["indistinguishable"])

    def test_gap_fold_and_normal(self):
        observations = fingerprint(self.panel, HERE)["observations"]
        self.assertEqual(list(map(len, observations["2022a"][0])), [0, 1])
        self.assertEqual(list(map(len, observations["2024b"][1])), [2, 1])

    def test_empty_fingerprint(self):
        self.panel["probes"] = self.panel["probes"][3:]
        result = fingerprint(self.panel, HERE)
        self.assertEqual(result["chosen"], ())
        self.assertEqual(result["indistinguishable"], [list(self.panel["releases"])])

    def test_offset_rejected(self):
        self.panel["probes"][0]["start"] += "Z"
        with self.assertRaises(ValueError):
            fingerprint(self.panel, HERE)
