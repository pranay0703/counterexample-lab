import unittest
from itertools import product

from test_timetable import demo
from timetable import Timetable

from connections import delay_limit, plan


class DelayedReports(unittest.TestCase):
    def test_delivery_at_departure_counts(self):
        data = demo()
        result = delay_limit(data)
        self.assertEqual(result["initial_regret"], 2)
        self.assertEqual(result["first_loss"]["delay"], 2)
        self.assertEqual(result["first_loss"]["worst_regret"], 8)
        self.assertEqual(plan(Timetable(data, report_delay=1))["worst_regret"], 2)

    def test_already_too_late(self):
        data = demo()
        for world in data["worlds"].values():
            world["news"] = [[7, "Too late"]]
        self.assertIsNone(delay_limit(data)["first_loss"])
        for world in data["worlds"].values():
            del world["news"]
        self.assertIsNone(delay_limit(data)["first_loss"])

    def test_loss_of_feasibility(self):
        data = demo()
        data["worlds"] = {
            s: {
                "trips": [
                    ["left", "Arcade", "L", 8, 10],
                    ["right", "Arcade", "R", 8, 10],
                    ["last", s, "Terminal", 10, 11],
                ],
                "news": [[3, s]],
            }
            for s in "LR"
        }
        first = delay_limit(data)["first_loss"]
        self.assertEqual(first["delay"], 6)
        self.assertEqual(first["status"], "no_common_policy")
        self.assertIsNone(first["worst_regret"])
        data["worlds"]["R"]["trips"] = []
        self.assertEqual(delay_limit(data)["status"], "unreachable")

    def test_compare_with_scanning_every_tick(self):
        for a, b in product(range(7), repeat=2):
            data = demo()
            for name, world in data["worlds"].items():
                world["news"][0][0] = a if name.startswith("east") else b
            # Cross-check by rewriting timestamps in the input, rather
            # than using the timetable's report delivery predicate.
            costs = []
            for _ in range(7):
                costs.append(plan(Timetable(data))["worst_regret"])
                for world in data["worlds"].values():
                    world["news"][0][0] += 1
            self.assertEqual(costs, sorted(costs))
            for world in data["worlds"].values():
                world["news"][0][0] -= 7
            first = delay_limit(data)["first_loss"]
            expected = next(
                (d for d, cost in enumerate(costs) if cost > costs[0]), None
            )
            self.assertEqual(first and first["delay"], expected)
