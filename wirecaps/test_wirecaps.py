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
