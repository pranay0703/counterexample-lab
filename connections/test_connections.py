import unittest

from test_timetable import demo
from timetable import Timetable

from connections import plan, replay


class JourneyTests(unittest.TestCase):
    def test_news_reduces_regret(self):
        data = demo()
        table = Timetable(data)
        r = plan(table)
        self.assertEqual(r["worst_regret"], 2)
        self.assertEqual(len(r["minimum_scenarios"]), 2)
        self.assertIsNone(r["policy"][0]["board"])
        self.assertEqual(replay(table, r["policy"]), r["replay"])
        for world in data["worlds"].values():
            world["news"][0][0] = 6
        self.assertEqual(plan(Timetable(data))["worst_regret"], 8)

    def test_three_way_lower_bound(self):
        data = demo()
        data["worlds"] = {
            s: {
                "trips": [
                    [a, "Arcade", "Terminal", 0, 10 if a != s else 17] for a in "abc"
                ]
            }
            for s in "abc"
        }
        r = plan(Timetable(data))
        self.assertEqual(r["worst_regret"], 7)
        self.assertEqual(r["minimum_scenarios"], list("abc"))

    def test_no_common_policy(self):
        data = demo()
        data["worlds"] = {
            s: {
                "trips": [
                    ["red", "Arcade", "A", 0, 2],
                    ["blue", "Arcade", "B", 0, 2],
                    ["end", s, "Terminal", 2, 5],
                ]
            }
            for s in "AB"
        }
        self.assertEqual(plan(Timetable(data))["status"], "no_common_policy")
        data["worlds"]["C"] = {"trips": []}
        self.assertEqual(plan(Timetable(data))["unreachable"], ["C"])

    def test_retain_departure_history(self):
        # A disappearing service at t=0 predicts which transfer to take at t=3.
        data = demo()
        data["worlds"] = {
            s: {
                "trips": [
                    ["ride", "Arcade", "H", 0, 3],
                    ["a", "H", "Terminal", 3, 6 if s == "a" else 9],
                    ["b", "H", "Terminal", 3, 6 if s == "b" else 9],
                ]
            }
            for s in "ab"
        }
        data["worlds"]["a"]["trips"].append(["clue", "Arcade", "Elsewhere", 0, 2])
        r = plan(Timetable(data))
        self.assertEqual(r["worst_regret"], 0)
        self.assertEqual(r["replay"]["b"]["decisions"][-1][-1], "b")

    def test_replay_rejects_unknown_service(self):
        table = Timetable(demo())
        policy = plan(table)["policy"]
        policy[0]["board"] = "ghost"
        with self.assertRaises(ValueError):
            replay(table, policy)

    def test_every_departure_at_a_distinct_tick(self):
        worlds = {
            str(i): {"trips": [[str(j), "A", "B", i * 20 + j, 999] for j in range(20)]}
            for i in range(7)
        }
        table = Timetable({"from": "A", "to": "B", "start": 0, "worlds": worlds})
        result = plan(table)
        self.assertEqual(result["worst_regret"], 0)
        self.assertEqual(len(result["replay"]["6"]["decisions"]), 121)

    def test_replay_rejects_boolean_clock(self):
        table = Timetable(demo())
        policy = plan(table)["policy"]
        policy[0]["when"]["time"] = False
        with self.assertRaisesRegex(ValueError, "missing or ambiguous"):
            replay(table, policy)

    def test_random_direct_boards_match_full_policy(self):
        from random import Random

        rng = Random(16)
        for _ in range(80):
            trips = [(str(i), rng.randrange(4)) for i in range(rng.randint(1, 8))]
            worlds = {
                str(i): {
                    "trips": [[k, "A", "B", t, rng.randint(5, 12)] for k, t in trips]
                }
                for i in range(rng.randint(1, 7))
            }
            table = Timetable(
                {"from": "A", "to": "B", "start": rng.randrange(4), "worlds": worlds}
            )
            self.assertEqual(plan(table), plan(table, specialize=False))

    def test_changing_board_or_news_requires_general_policy(self):
        worlds = {
            str(i): {"trips": [["A", "x", "y", 1, 9], ["B", "x", "y", 1, 11]]}
            for i in range(2)
        }
        worlds["1"]["trips"][1][-1] = 5
        worlds["1"]["news"] = [[1, "faster B"]]
        table = Timetable({"from": "x", "to": "y", "start": 0, "worlds": worlds})
        self.assertEqual(plan(table)["worst_regret"], 0)
        self.assertEqual(plan(table), plan(table, specialize=False))
