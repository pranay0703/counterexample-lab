"""Offline source and optimality checks, without benchmark-only packages."""

import json
import unittest
from statistics import median

import trials  # noqa: F401

from versions import HERE, grid, registry  # isort: skip
from withdrawals import anchored, controls  # isort: skip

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
