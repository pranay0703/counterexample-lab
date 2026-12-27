import unittest

from roundpanel import DEMO, diagnose, evaluate, trees


class PanelTests(unittest.TestCase):
    def test_catalan(self):
        self.assertEqual(
            [len(trees(0, n)) for n in range(2, 9)], [1, 2, 5, 14, 42, 132, 429]
        )

    def test_balanced_probe(self):
        r = diagnose(DEMO)
        self.assertEqual(len(r["compatible"]), 6)
        p = r["probe"]
        self.assertEqual(p["worst_remaining"], 3)
        for output, ids in p["partitions"].items():
            replay = diagnose(DEMO + [dict(x=p["x"], sum=float.fromhex(output))])
            self.assertEqual(list(replay["compatible"]), ids)

    def test_three_way_conflict(self):
        h = 2.0**54
        rows = [dict(x=x, sum=0) for x in ([h, -h, 1, 0], [h, 0, -h, 1], [1, h, 0, -h])]
        r = diagnose([dict(x=[0] * 4, sum=0)] + rows)
        self.assertEqual(r["minimum_conflict_rows"], (1, 2, 3))
        for i, t in r["drop_row_witnesses"].items():
            self.assertEqual(
                [evaluate(t, row["x"]) for row in rows],
                [float(i == j) for j in (1, 2, 3)],
            )

    def test_negative_zero(self):
        self.assertEqual(
            diagnose([dict(x=[-0.0, -0.0], sum=0)])["minimum_conflict_rows"], (0,)
        )
        self.assertEqual(
            len(diagnose([dict(x=[-0.0, -0.0], sum=-0.0)])["compatible"]), 1
        )

    def test_reject_malformed(self):
        for x in ([1], [1, float("inf")], [True, 1], [1] * 9):
            with self.assertRaises(ValueError):
                diagnose([dict(x=x, sum=0)])
