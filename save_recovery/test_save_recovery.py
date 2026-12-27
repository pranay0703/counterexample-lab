import json
import unittest
from pathlib import Path

from save_recovery import analyze, crashes


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(Path(__file__).with_name("rotating.json").read_text())
        self.worlds = list(crashes(self.spec))

    def check(self, *indices):
        return analyze(self.spec, self.worlds, sum(1 << i for i in indices))

    def test_observation_collision(self):
        result = self.check(2, 3)["conflict"]
        self.assertEqual(result["visible"]["pointer"], "right")
        self.assertEqual(
            [c["legal_reads"] for c in result["cuts"]], [["right"], ["left"]]
        )
        self.assertEqual([c["acknowledged"] for c in result["cuts"]], [1, 2])

    def test_no_legal_read(self):
        self.assertEqual(self.check()["conflict"]["cuts"][0]["legal_reads"], [])

    def test_decoder_handles_every_remaining_cut(self):
        table = self.check(2, 3, 4)
        self.assertEqual(table["crashes"], 13)
        self.assertEqual(len(table["decoder"]), 2)
        for c in self.worlds:
            if not c.excluded_by & 28:
                self.assertIn(c.visible[-1], c.eligible)

    def test_partial_save_observable_before_flush(self):
        # Group-flushing after publishing the pointer can expose stale left data.
        failure = self.check(2, 5)["conflict"]
        self.assertIn(2, [c["pending"] for c in failure["cuts"]])

    def test_duplicate_write_rejected(self):
        self.spec["saves"][0].append(["right", "full"])
        with self.assertRaises(ValueError):
            list(crashes(self.spec))
