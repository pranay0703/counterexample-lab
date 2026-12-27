import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from wirecaps import DEMO, encode, solve


class Tests(unittest.TestCase):
    def test_reordering(self):
        out = solve(DEMO)
        self.assertEqual(out["candidates"], 5)
        self.assertEqual(out["solution"]["order"], (0, 1))
        self.assertEqual(out["solution"]["sizes"], [6, 8])
        self.assertEqual(
            len(encode(b"customer_name14", b"customer_namecustomer_id")), 7
        )

    def test_conflict(self):
        data = deepcopy(DEMO)
        data["files"][1]["cap"] = 7
        r = solve(data)
        self.assertEqual(r["minimum_conflict"], (0, 1))
        self.assertEqual([r["relax_one"][i]["sizes"][i] for i in range(2)], [7, 8])

    def test_empty_best(self):
        with TemporaryDirectory() as d:
            Path(d, "packet").write_bytes(bytes(range(256)))
            out = solve(
                {"atoms": ["ab"], "files": [{"path": "packet", "cap": 300}]}, Path(d)
            )
            self.assertEqual(out["dictionary_hex"], "")

    def test_two_unattainable(self):
        r = solve({"atoms": [], "files": [{"text": "", "cap": 0}] * 2})
        self.assertEqual(r["minimum_conflict"], (0,))
        self.assertEqual(r["relax_one"], {0: None, 1: None})

    def test_bounds(self):
        with self.assertRaises(ValueError):
            solve({"atoms": ["ab"] * 7, "files": []})

    def test_simultaneous_repair(self):
        spec = deepcopy(DEMO)
        for f in spec["files"]:
            f["cap"] = 1
        out = solve(spec)
        self.assertEqual(out["relax_one"], {0: None, 1: None})
        plan = out["minimum_extra_bytes"]
        self.assertEqual(plan["increase"], [6, 6])
        self.assertEqual(plan["total"], 12)
        self.assertEqual(plan["order"], (1, 0))
        dictionary = bytes.fromhex(plan["dictionary_hex"])
        for f, delta in zip(spec["files"], plan["increase"], strict=True):
            self.assertEqual(
                len(encode(f["text"].encode(), dictionary)), f["cap"] + delta
            )

    def test_joint_minimum_against_all_smaller_budget_allocations(self):
        # Search cap assignments directly, independently of shortfall ranking.
        from itertools import product

        for caps in product(range(4, 7), repeat=2):
            spec = deepcopy(DEMO)
            for f, cap in zip(spec["files"], caps, strict=True):
                f["cap"] = cap
            plan = solve(spec)["minimum_extra_bytes"]
            self.assertEqual(plan["total"], sum(plan["increase"]))
            for total in range(plan["total"] + 1):
                for i in range(total + 1):
                    spec["files"][0]["cap"] = caps[0] + i
                    spec["files"][1]["cap"] = caps[1] + total - i
                    if "solution" in solve(spec):
                        self.assertEqual(plan["total"], total)
                        self.assertLessEqual(max(plan["increase"]), max(i, total - i))
