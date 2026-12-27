import json
import unittest
from fractions import Fraction as Q

from exposure import EXAMPLE, adjacent, analyze, duration


class Envelopes(unittest.TestCase):
    def test_attainment(self):
        spec = json.loads(EXAMPLE.read_text())
        r = analyze(spec)
        self.assertEqual(r["minimum"]["durations"], [1, 0])
        self.assertEqual(r["maximum"]["durations"], [10, 4])
        for bound in (r["minimum"], r["maximum"]):
            curve = bound["waveform"]
            self.assertTrue(all(dict(curve)[t] == y for t, y in spec["samples"]))
            self.assertTrue(
                all(abs(a - b) <= v - u for (u, a), (v, b) in adjacent(curve))
            )

    def test_saturated_slope(self):
        r = analyze(
            {"samples": [[0, 0], [3, 2]], "slope": "2/3", "levels": [["1/3", 3]]}
        )
        self.assertEqual(r["width"], 0)
        self.assertEqual(r["minimum"]["exposure"], Q(15, 2))

    def test_plateau_and_crossings(self):
        self.assertEqual(duration([(Q(0), Q(2)), (Q(1), Q(2))], Q(2)), 0)
        self.assertEqual(duration([(Q(0), Q(2)), (Q(3), Q(-2))], Q(0)), Q(3, 2))

    def test_invalid(self):
        for patch in [
            {"slope": 0},
            {"samples": [[1, 0], [0, 0]]},
            {"samples": [[0, 0], [1, 2]]},
            {"levels": [[0, -1]]},
            {"slope": "1e1000"},
        ]:
            with self.assertRaises(ValueError):
                analyze(json.loads(EXAMPLE.read_text()) | patch)


class QueryPlanning(unittest.TestCase):
    def test_demo(self):
        r = analyze(json.loads(EXAMPLE.read_text()))
        self.assertEqual(r["worst_remaining"]["width"], 9)
        self.assertEqual(r["recommended_time"], 5)

    def test_no_gain_for_single_level(self):
        spec = json.loads(EXAMPLE.read_text()) | {"levels": [[1, 1]]}
        r = analyze(spec)
        self.assertTrue(all(o["guaranteed_gain"] == 0 for o in r["options"]))

    def test_adversary_against_direct_integration(self):
        # All corners on these examples are half integers. Quarter-step checks
        # sample both the corners and the linear intervals between them.
        for a, b in [(0, 1), (3, -1), (-2, -2), (1, 2)]:
            spec = {
                "samples": [[0, a], [6, b]],
                "slope": 1,
                "levels": [[-1, 3], [1, 2], [2, 1]],
                "candidates": [1, 2, 3, 4, 5],
            }
            r = analyze(spec)
            for o in r["options"]:
                lo, hi = o["feasible"]
                x = o["time"]
                widths = {
                    Q(i, 4): analyze(
                        {
                            "samples": [[0, a], [int(x), str(Q(i, 4))], [6, b]],
                            "slope": 1,
                            "levels": spec["levels"],
                        }
                    )["width"]
                    for i in range(int(lo * 4), int(hi * 4) + 1)
                }
                self.assertEqual(max(widths.values()), widths[o["worst_reply"]])
                self.assertEqual(
                    r["width"] - max(widths.values()), o["guaranteed_gain"]
                )

    def test_existing_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            analyze(json.loads(EXAMPLE.read_text()) | {"candidates": [10]})
