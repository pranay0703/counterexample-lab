import unittest
from copy import deepcopy
from itertools import product
from random import Random

from suffixstate import DEMO, compile_upgrade


class UpgradeTests(unittest.TestCase):
    def test_delayed_divergence(self):
        plan = compile_upgrade(DEMO)
        self.assertEqual(plan["tag_bits"], 1)
        self.assertEqual(
            plan["collision"],
            {
                "old_state": "open",
                "histories": [[], ["flag"]],
                "prefix_reads": ["open", "open"],
                "suffix": ["ship"],
                "final_reads": ["done", "review"],
            },
        )

    def test_redundant_distinctions_and_unreachable_states_cost_nothing(self):
        spec = deepcopy(DEMO)
        spec["new"]["read"]["audit"] = "done"
        spec["new"]["steps"]["ghost"] = {"flag": "sent", "ship": "ghost"}
        spec["new"]["read"]["ghost"] = "unreachable"
        plan = compile_upgrade(spec)
        self.assertEqual(len(plan["rows"]), 2)
        self.assertEqual(plan["tag_bits"], 0)
        self.assertIsNone(plan["collision"])

    def test_three_distinct_states_need_two_bits(self):
        spec = deepcopy(DEMO)
        spec["old"]["steps"]["open"]["ship"] = "open"
        spec["new"]["steps"]["flagged"]["ship"] = "sent"
        spec["new"]["read"]["flagged"] = "alert"
        plan = compile_upgrade(spec)
        self.assertEqual((plan["tag_count"], plan["tag_bits"]), (3, 2))
        self.assertEqual(plan["collision"]["suffix"], [])

    def test_invalid_target_and_alphabet(self):
        for row in [{"ship": "open"}, {"ship": "open", "flag": "gone"}]:
            spec = deepcopy(DEMO)
            spec["old"]["steps"]["open"] = row
            with self.assertRaises(ValueError):
                compile_upgrade(spec)

    def test_random_machines_against_direct_replay(self):
        rng = Random(191)
        events = ["x", "y"]
        states = ["a", "b", "c"]

        def machine():
            return {
                "initial": "a",
                "steps": {s: {e: rng.choice(states) for e in events} for s in states},
            }

        for _ in range(40):
            spec = {"old": machine(), "new": machine()}
            spec["new"]["read"] = {s: rng.choice(["up", "down"]) for s in states}
            plan = compile_upgrade(spec)
            rows = {tuple(r["at"]): r for r in plan["rows"]}
            for word in product(events, repeat=6):
                pos, x, y = plan["initial"], "a", "a"
                for e in word:
                    pos = rows[tuple(pos)]["steps"][e]
                    x = spec["old"]["steps"][x][e]
                    y = spec["new"]["steps"][y][e]
                    self.assertEqual(
                        (pos[0], rows[tuple(pos)]["read"]), (x, spec["new"]["read"][y])
                    )
                    self.assertLess(pos[1], plan["tag_count"])
