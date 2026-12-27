import unittest
from itertools import product

from anchors import price_vector, protected


def grid(cells):
    return {
        "rows": [f"r{i}" for i in range(len(cells))],
        "columns": [f"c{j}" for j in range(len(cells[0]))],
        "cells": cells,
    }


class AnchorTests(unittest.TestCase):
    def test_every_small_grid(self):
        for labels in product(("pass", "fail", "unknown"), repeat=6):
            scan = grid([list(labels[:3]), list(labels[3:])])
            names = scan["rows"] + scan["columns"]
            costs = dict(zip(names, (0, 3, 2, 5, 0), strict=True))
            pairs = list(product(scan["rows"], scan["columns"]))
            forbidden = {p for p, v in zip(pairs, labels, strict=True) if v != "pass"}
            candidates = []
            for mask in range(1 << len(names)):
                removed = {v for j, v in enumerate(names) if mask & (1 << j)}
                if all(x in removed or y in removed for x, y in forbidden):
                    candidates.append((sum(costs[x] for x in removed), removed))
            report = protected(scan, costs)
            self.assertEqual(
                price_vector(scan, costs), [p["cost"] for p in report["plans"]]
            )
            self.assertEqual(
                [tuple(p["keep"]) for p in report["plans"]],
                [p for p in pairs if p not in forbidden],
            )
            for plan in report["plans"]:
                keep = set(plan["keep"])
                self.assertTrue(keep.isdisjoint(plan["withdraw"]))
                self.assertIn((plan["cost"], set(plan["withdraw"])), candidates)
                self.assertEqual(
                    plan["cost"],
                    min(c for c, removed in candidates if keep.isdisjoint(removed)),
                )

    def test_dense_complement_uses_cuts(self):
        cells = [["fail" if i == j else "pass" for j in range(8)] for i in range(8)]
        report = protected(grid(cells))
        self.assertEqual(report["method"], "cuts")
        self.assertEqual(len(report["plans"]), 56)
        self.assertEqual(price_vector(grid(cells)), [8] * 56)
        for plan in report["plans"]:
            self.assertEqual(plan["cost"], 8)
            self.assertTrue(set(plan["keep"]).isdisjoint(plan["withdraw"]))
            for i in range(8):
                self.assertTrue({f"r{i}", f"c{i}"}.intersection(plan["withdraw"]))

    def test_prices_and_witnesses(self):
        data = grid([["pass", "pass"], ["fail", "pass"]])
        huge = 10**80
        result = protected(data, {"r0": 0, "r1": huge, "c0": huge + 1, "c1": 1})
        self.assertEqual([p["cost"] for p in result["plans"]], [huge, huge, huge + 1])
        result["plans"][0]["withdraw"].clear()
        self.assertEqual(result["plans"][1]["withdraw"], ["r1"])
        with self.assertRaises(ValueError):
            protected(data, {"r0": -1, "r1": 2, "c0": 3, "c1": 5})
