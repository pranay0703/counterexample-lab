import unittest
from itertools import product

from deferrals import solve, verify

GRID = {
    "rows": ["a", "b"],
    "columns": ["c", "d"],
    "cells": [["pass", "fail"], ["unknown", "conflict"]],
}


class Deferrals(unittest.TestCase):
    def test_exhaustive(self):
        ids = "abcd"
        for statuses in product(["pass", "fail"], repeat=4):
            grid = GRID | {"cells": [list(statuses[:2]), list(statuses[2:])]}
            edges = [
                set(e)
                for e, s in zip(product("ab", "cd"), statuses, strict=True)
                if s == "fail"
            ]
            candidates = [
                set(i for i, bit in zip(ids, bits, strict=True) if bit)
                for bits in product([0, 1], repeat=4)
            ]
            covers = [c for c in candidates if all(e & c for e in edges)]
            for values in product(range(3), repeat=4):
                weights = dict(zip(ids, values, strict=True))
                costs = [sum(weights[i] for i in c) for c in covers]
                winners = [
                    c for c, k in zip(covers, costs, strict=True) if k == min(costs)
                ]
                result = solve(grid, weights)
                self.assertIn(set(result["withdraw"]), winners)
                self.assertTrue(verify(grid, result, weights)["verified"])
                self.assertEqual(result["cost"], min(costs))
                for i in ids:
                    want = (
                        "forced"
                        if all(i in c for c in winners)
                        else "optional"
                        if any(i in c for c in winners)
                        else "never"
                    )
                    self.assertEqual(result["membership"][i], want)

    def test_uncertain(self):
        self.assertEqual(solve(GRID)["cost"], 2)
        report = solve(GRID, mode="observed")
        self.assertEqual(report["cost"], 1)
        self.assertEqual(len(report["inconclusive"]), 2)

    def test_invalid(self):
        for grid in [
            GRID | {"rows": ["a", "a"]},
            GRID | {"cells": [["pass"]]},
            GRID | {"rows": ["c", "a"]},
        ]:
            with self.assertRaises(ValueError):
                solve(grid)

    def test_tampering(self):
        r = solve(GRID)
        for patch in [
            {"charges": []},
            {"cost": True},
            {"charges": [["b", "c", 2]]},
            {"membership": {}},
            {"withdraw": []},
            {"inconclusive": []},
        ]:
            with self.assertRaises(ValueError):
                verify(GRID, r | patch)

    def test_require_explicit_weaker_policy(self):
        r = solve(GRID, mode="observed")
        with self.assertRaises(ValueError):
            verify(GRID, r)
        self.assertTrue(verify(GRID, r, mode="observed")["verified"])
