"""Offline source and optimality checks, without benchmark-only packages."""

import json
import unittest
from statistics import median

import trials  # noqa: F401

from versions import HERE, grid, registry  # isort: skip
from withdrawals import anchored, controls  # isort: skip

from anchors import protected
from deferrals import solve, verify


class PublicReleases(unittest.TestCase):
    def test_versions_from_recorded_bounds(self):
        data = registry()

        def parts(version):
            return tuple(map(int, version.split(".")))

        for name, spec in data["requirements"].items():
            upper, lower = spec.split(",")
            expected = [
                version
                for version in data["starlette"]
                if parts(lower.removeprefix(">="))
                <= parts(version)
                < parts(upper.removeprefix("<"))
            ]
            self.assertEqual(expected, data["accepted"][name])
        self.assertEqual(len(data["accepted"]), 16)
        self.assertEqual(len(data["starlette"]), 12)

    def test_batch_prices_and_trials(self):
        scan = grid()
        for policy, costs in controls(scan).items():
            report = protected(scan, costs)
            self.assertEqual(report["rectangles"], 7)
            plans = report["plans"]
            self.assertEqual(
                [tuple(p["keep"]) for p in plans],
                [pair for pair, _ in anchored(scan, costs)],
            )
            for name in ("withdrawals", "flow-initial", "flow-batch"):
                raw = json.loads((HERE / f"{name}-arm64.json").read_text())
                record = raw["comparisons"][policy]
                self.assertEqual(record["costs"], [p["cost"] for p in plans])
                for method, ns in record["ns"].items():
                    self.assertEqual(len(ns), 24 if name == "withdrawals" else 120)
                    self.assertEqual(record["median_ns"][method], median(ns))

    def test_grouped_projection(self):
        from price_vector import grouped, price_vector

        data = json.loads((HERE / "price-vector-arm64.json").read_text())
        for policy, costs in controls(grid()).items():
            self.assertEqual(grouped(grid(), costs), price_vector(grid(), costs))
            record = data["comparisons"][policy]
            for method, ns in record["ns"].items():
                self.assertEqual(len(ns), 120)
                self.assertEqual(median(ns), record["median_ns"][method])
        crossing = {
            "rows": ["a", "b"],
            "columns": ["c", "d", "e"],
            "cells": [["pass", "pass", "unknown"], ["blocked", "pass", "pass"]],
        }
        self.assertEqual(price_vector(crossing), [2, 2, 2, 2])
        with self.assertRaises(ValueError):
            grouped(crossing, None)

    def test_all_protected_pairs_without_flow(self):
        scan = grid()
        data = json.loads((HERE / "withdrawals-arm64.json").read_text())
        self.assertEqual(data["accepted"], 22)
        for policy, costs in controls(scan).items():
            archive = data["comparisons"][policy]
            optimum = []
            for (row, col), weights in anchored(scan, costs):
                actual = solve(scan, weights)
                self.assertTrue(verify(scan, actual, weights)["verified"])
                # Enumerate every nonempty set of retained Starlette releases
                # including the protected one. Positive costs force all compatible
                # FastAPI releases to stay. Drop sets conflicting with the anchor.
                required = 1 << scan["columns"].index(col)
                masks = [
                    sum(1 << i for i, state in enumerate(states) if state == "pass")
                    for states in scan["cells"]
                ]
                allowed = masks[scan["rows"].index(row)]
                best = sum(costs.values())
                chosen = allowed
                while chosen:
                    if chosen & required:
                        price = sum(
                            costs[x]
                            for x, m in zip(scan["rows"], masks, strict=True)
                            if chosen & ~m
                        )
                        price += sum(
                            costs[x]
                            for i, x in enumerate(scan["columns"])
                            if not chosen >> i & 1
                        )
                        best = min(best, price)
                    chosen = (chosen - 1) & allowed
                self.assertEqual(actual["cost"], best)
                optimum.append(best)
            self.assertEqual(optimum, archive["costs"])
            for method, values in archive["ns"].items():
                self.assertEqual(len(values), 24)
                self.assertEqual(median(values), archive["median_ns"][method])

    def test_pin_repair_policy(self):
        from versions import policy

        import intenttags

        archive = json.loads((HERE / "pins-arm64.json").read_text())
        data = registry()["accepted"]
        for start, expected in enumerate(archive["alphabet"]):
            spec = policy(start)
            direct = intenttags.solve(spec)
            self.assertEqual(direct["alphabet"], expected)
            self.assertTrue(intenttags.verify(spec, direct))
            self.assertEqual(expected, intenttags.solve(spec, direct=False)["alphabet"])
            for i, x in enumerate(spec["left"]):
                for j, y in enumerate(spec["right"]):
                    left, right = x["id"], y["id"]
                    for action in spec["allowed"][i][j]:
                        if right in data[left]:
                            self.assertEqual(action, "keep")
                        else:
                            side, version = action.split("=")
                            if side == "fastapi":
                                self.assertIn(right, data[version])
                            else:
                                self.assertEqual(side, "starlette")
                                self.assertIn(version, data[left])

    def test_archived_run_lengths_and_medians(self):
        for name, expected in [("preprocess", 6), ("pins", 6), ("packets", 6)]:
            record = json.loads((HERE / f"{name}-arm64.json").read_text())
            for group in record.get("comparison", {"all": record}).values():
                for method, values in group["ns"].items():
                    self.assertEqual(len(values), expected)
                    self.assertGreater(min(values), 0)
                    self.assertEqual(median(values), group["median_ns"][method])
        totals = json.loads((HERE / "budgets-arm64.json").read_text())["totals"]
        for policy in totals.values():
            self.assertLessEqual(
                policy["payload"]["payload"], policy["fixed"]["payload"]
            )
            self.assertLessEqual(policy["payload"]["excess"], policy["fixed"]["excess"])
