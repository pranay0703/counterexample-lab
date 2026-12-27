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
