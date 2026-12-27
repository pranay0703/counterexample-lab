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

    def test_fractional_sweep_matches_direct_waveforms(self):
        # Test a nonuniform time series, repeated levels, overlapping shoulders
        # and a gap whose slope saturates the constraint.
        spec = {
            "samples": [[0, "1/3"], [3, "1/2"], [5, "7/2"], [11, "-1/2"]],
            "slope": "3/2",
            "levels": [["-1/2", 2], ["2/3", "1/5"], ["2/3", 3], [3, "5/7"]],
            "candidates": ["1/5", 2, "7/2", 4, "19/3", 8],
        }
        report = analyze(spec)
        slope = Q(spec["slope"])
        for option in report["options"]:
            x = option["time"]
            lo, hi = option["feasible"]
            gap = next(
                i
                for i, (p, q) in enumerate(adjacent(spec["samples"]))
                if p[0] < x < q[0]
            )
            probes = {lo, hi}
            for z, _ in spec["levels"]:
                level = Q(z)
                probes.add(level)
                for t, a in spec["samples"][gap : gap + 2]:
                    r = abs(t - x) * slope - abs(Q(a) - level)
                    probes.update([level - r, level + r])
            values = []
            for y in probes:
                if lo <= y <= hi:
                    amended = spec["samples"].copy()
                    amended.insert(gap + 1, [str(x), str(y)])
                    width = analyze(
                        {
                            "samples": amended,
                            "slope": spec["slope"],
                            "levels": spec["levels"],
                        }
                    )["width"]
                    values.append((width, y))
            self.assertEqual(
                max(values),
                (report["width"] - option["guaranteed_gain"], option["worst_reply"]),
            )
            self.assertGreaterEqual(option["guaranteed_gain"], 0)

    def test_flat_zero_uncertainty_prefers_latest_reply_and_earliest_time(self):
        result = analyze(
            {
                "samples": [[0, 0], [4, 0]],
                "slope": 1,
                "levels": [[10, 1]],
                "candidates": [3, 2, 1],
            }
        )
        self.assertEqual(result["recommended_time"], 1)
        self.assertEqual([o["worst_reply"] for o in result["options"]], [1, 2, 1])


class ExactSweep(unittest.TestCase):
    def test_height_domain_agrees_with_time_integral(self):
        from random import Random

        from exposure import envelope, envelope_durations

        rng = Random(790)
        for _ in range(100):
            # Include saturated ramps, repeated levels and negative coordinates.
            slope = Q(rng.randint(1, 5))
            points = [(Q(0), Q(-10))]
            for i in range(1, 8):
                points.append(
                    (Q(i), points[-1][1] + rng.randint(-int(slope), int(slope)))
                )
            levels = [(Q(rng.randint(-40, 40), 2), 1) for _ in range(6)]
            for sign in (-1, 1):
                curve = envelope(points, slope, sign)
                self.assertEqual(
                    envelope_durations(curve, slope, levels),
                    [duration(curve, z) for z, _ in levels],
                )

    def test_integer_dispatch_keeps_rational_types(self):
        result = analyze(
            {
                "samples": [[0, -2], [5, 3]],
                "slope": 3,
                "levels": [[0, 1], [3, 4]],
                "candidates": [1, 2, 3, 4],
            }
        )
        for row in result["options"]:
            for v in [
                row["time"],
                *row["feasible"],
                row["worst_reply"],
                row["guaranteed_gain"],
            ]:
                self.assertIsInstance(v, Q)


class BatchedQueries(unittest.TestCase):
    def test_batch_matches_scalar_over_all_admissible_values(self):
        from random import Random

        from exposure import rank_candidates, uncertainty, worst_reply

        rng = Random(1530)
        for _ in range(80):
            speed = rng.randint(1, 5)
            points = [(0, rng.randint(-8, 8))]
            for tick in [4, 8, 12]:
                points.append(
                    (tick, points[-1][1] + rng.randint(-4 * speed, 4 * speed))
                )
            levels = [(rng.randint(-15, 15), rng.randint(1, 5)) for _ in range(8)]
            times = [t for t in range(1, 12) if t % 4]
            batch = list(rank_candidates(points, times, speed, levels))
            for t, low, high, reply, gain in batch:
                (i, a), (j, b) = points[t // 4 : t // 4 + 2]
                scores = [
                    (
                        uncertainty(t - i, a, y, speed, levels)
                        + uncertainty(j - t, y, b, speed, levels),
                        y,
                    )
                    for y in range(low, high + 1)
                ]
                width, answer = max(scores)
                self.assertEqual(reply, answer)
                self.assertEqual(
                    gain, speed * (uncertainty(j - i, a, b, speed, levels) - width)
                )
                single = worst_reply((i, a), (j, b), t, speed, levels)
                self.assertEqual(single["worst_reply"], reply)

    def test_no_effective_level_picks_right_endpoint(self):
        from exposure import rank_candidates

        self.assertEqual(
            list(rank_candidates([[1, 1], [3, 3]], [2], 1, [[100, 2]])),
            [(2, 2, 2, 2, 0)],
        )
