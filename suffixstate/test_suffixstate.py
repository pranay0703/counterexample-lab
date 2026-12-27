import json
import unittest
from copy import deepcopy
from itertools import product
from random import Random

from suffixstate import DEMO, compile_upgrade, verify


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

    def test_long_product_cycle_uses_linear_size_examples(self):
        def cycle(n):
            return {
                "initial": "0",
                "steps": {str(i): {"tick": str((i + 1) % n)} for i in range(n)},
            }

        spec = {"old": cycle(63), "new": cycle(64)}
        spec["new"]["read"] = {str(i): str(i) for i in range(64)}
        plan = compile_upgrade(spec)
        self.assertEqual(verify(spec, plan)["minimum_tags"], 64)
        self.assertEqual(len(plan["rows"]), 63 * 64)
        self.assertEqual(plan["tag_count"], 64)
        self.assertEqual(plan["collision"]["histories"], [[], ["tick"] * 63])
        self.assertIsNone(plan["rows"][0]["via"])
        for prev, row in zip(plan["rows"][:-1], plan["rows"][1:], strict=True):
            self.assertEqual(row["via"], {"from": prev["at"], "event": "tick"})
        self.assertLess(len(json.dumps(plan)), 1_000_000)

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
            self.assertEqual(verify(spec, plan)["minimum_tags"], plan["tag_count"])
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

    def test_altered_table_delayed_divergence(self):
        plan = compile_upgrade(DEMO)
        plan["rows"][0]["steps"]["flag"] = ["open", 0]
        with self.assertRaisesRegex(ValueError, "flag.*ship"):
            verify(DEMO, plan)

    def test_future_equivalence_is_not_equality_of_states(self):
        spec = deepcopy(DEMO)
        spec["new"]["read"]["audit"] = "done"
        plan = compile_upgrade(spec)
        self.assertGreater(verify(spec, plan)["reachable_pairs"], len(plan["rows"]))
        redundant = compile_upgrade(DEMO)
        for row in redundant["rows"]:
            if row["read"] == "review":
                row["read"] = "done"
        with self.assertRaisesRegex(ValueError, "indistinguishable"):
            verify(spec, redundant)

    def test_certificate_tampering(self):
        for mutate in [
            lambda p: p.update(tag_count=3, tag_bits=2),
            lambda p: p["initial"].__setitem__(1, False),
            lambda p: p["rows"][1].update(via=None),
            lambda p: p["rows"][1]["steps"].pop("flag"),
            lambda p: p["collision"]["suffix"].append("ship"),
            lambda p: p["collision"]["histories"][1].append("flag"),
            lambda p: p["rows"].append(p["rows"][0]),
        ]:
            plan = compile_upgrade(DEMO)
            mutate(plan)
            with self.assertRaises(ValueError):
                verify(DEMO, plan)

    def test_shortest_failure_across_legacy_and_new_models(self):
        plan = compile_upgrade(DEMO)
        plan["rows"][1]["steps"]["flag"] = ["closed", 0]
        plan["rows"][2]["read"] = "wrong"
        with self.assertRaisesRegex(ValueError, r"after \['ship'\]"):
            verify(DEMO, plan)
        plan["rows"][2]["read"] = "done"
        with self.assertRaisesRegex(ValueError, r"after \['flag', 'flag'\]"):
            verify(DEMO, plan)
