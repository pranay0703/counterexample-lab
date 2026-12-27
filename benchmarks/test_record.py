"""Keep the published table tied to its raw observations and inputs."""

import json
import math
import unittest

from measure import ROOT, summary


class RecordTests(unittest.TestCase):
    def setUp(self):
        notes = ROOT / "benchmarks"
        self.record = json.loads((notes / "macos-arm64.json").read_text())
        self.table = (notes / "README.md").read_text()
        self.front = (ROOT / "README.md").read_text()

    def test_quoted_medians_and_ranges(self):
        for label in ["watermarks", "scrapetwins"]:
            case = self.record[label]
            medians = []
            for call in case["calls"].values():
                self.assertEqual(len(call["samples_ns"]), self.record["repeats"])
                self.assertEqual(call, summary(call["samples_ns"]))
                median, lo, hi = (
                    call[key] / 1e6 for key in ("median_ns", "min_ns", "max_ns")
                )
                self.assertIn(f"{median:.2f} ({lo:.2f}–{hi:.2f})", self.table)
                medians.append(median)
            ratio = round(medians[0] / medians[1], 2)
            self.assertEqual(ratio, case["baseline_over_alternative"])
            self.assertIn(f"{ratio:.2f}×", self.table)
            self.assertIn(f"{medians[0]:.2f} to {medians[1]:.2f} ms", self.front)

    def test_combinatorial_totals(self):
        cases = self.record["coverage"]
        streams = json.loads((ROOT / "watermarks/engine/stress.json").read_text())
        self.assertFalse(streams.get("before"))
        lengths = [len(v) for v in streams["producers"].values()]
        orders = math.factorial(sum(lengths)) // math.prod(
            math.factorial(v) for v in lengths
        )
        self.assertEqual(cases["watermarks"]["orders"], orders)
        self.assertEqual(cases["watermarks"]["lossless"] * 4, orders)
        panel = json.loads((ROOT / "roundpanel/stress.json").read_text())
        n = len(panel[0]["x"])
        self.assertEqual(
            cases["roundpanel"]["searched"], math.comb(2 * n - 2, n - 1) // n
        )
        spec = json.loads((ROOT / "scrapetwins/stress.json").read_text())
        self.assertEqual(
            cases["scrapetwins"]["histories"],
            (1 + len(spec["latencies"])) ** spec["ticks"],
        )
