"""Check the binary bridge and rank order without NumPy or the CLI protocol."""

import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from field.resident import load  # noqa: E402

from roundpanel import evaluate, trees  # noqa: E402


class ResidentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        library = Path(temp.name) / "resident.so"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                "-fno-fast-math",
                "-shared",
                "-fPIC",
                str(ROOT / "native/resident.cpp"),
                "-o",
                str(library),
            ],
            check=True,
        )
        cls.query = staticmethod(load(library))

    def test_scalar_rank_order(self):
        rng = random.Random(294)
        values = [0.0, -0.0, math.ulp(0.0), 1.0, -1.0, 2.0**54, -(2.0**54)]
        for n in range(2, 9):
            candidates = trees(0, n)
            for _ in range(4):
                rows = [rng.choices(values, k=n) for _ in range(7)]
                targets = {
                    str(i): [evaluate(tree, x) for x in rows]
                    for i, tree in enumerate(rng.choices(candidates, k=3))
                }
                targets["arbitrary"] = rng.choices(values, k=len(rows))
                reports = self.query(rows, targets)
                for name, sums in targets.items():
                    active = candidates
                    prefix = []
                    for row, y in zip(rows, sums, strict=True):
                        active = [
                            t for t in active if evaluate(t, row).hex() == y.hex()
                        ]
                        prefix.append(len(active))
                    self.assertEqual(
                        reports[name],
                        {
                            "searched": len(candidates),
                            "prefix_matches": prefix,
                            "compatible_count": len(active),
                            "witness": active[0] if active else None,
                        },
                    )

    def test_capacity_and_signed_zero(self):
        rows = [[-0.0] * 12 for _ in range(32)]
        targets = {str(i): [-0.0] * i + [0.0] * (32 - i) for i in range(1, 33)}
        for name, report in self.query(rows, targets).items():
            i = int(name)
            self.assertEqual(report["prefix_matches"], [58786] * i + [0] * (32 - i))
            self.assertEqual(report["witness"] is None, i != 32)

    def test_failure_does_not_poison_next_call(self):
        for rows, targets in [
            ([], {"a": []}),
            ([[0, 0]], {}),
            ([[0, 0]], {"": [0]}),
            ([[0, 0], [1]], {"a": [0, 1]}),
            ([[0, 0]], {"a": []}),
            ([[0, 0]], {"a": [math.nan]}),
            ([[0, False]], {"a": [0]}),
            ([[0, 0]], {str(i): [0] for i in range(33)}),
            ([[0, 0]] * 33, {"a": [0] * 33}),
            ([[0] * 13], {"a": [0]}),
            ([[1e308, 1e308, -1e308]], {"a": [1e308]}),
        ]:
            with self.assertRaises(ValueError):
                self.query(rows, targets)
            self.assertEqual(self.query([[1, 2]], {"ok": [3]})["ok"]["witness"], (0, 1))


if __name__ == "__main__":
    unittest.main()
