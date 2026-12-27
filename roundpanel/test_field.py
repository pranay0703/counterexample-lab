"""Audit the public archive and published metrics without third-party packages."""

import json
import math
import statistics
import unittest
from fractions import Fraction
from pathlib import Path

from field.station import DIGEST, YEARS, read

HERE = Path(__file__).resolve().parent / "field"


class StationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((HERE / "macos-arm64.json").read_text())
        cls.rows = read()

    def test_shape(self):
        self.assertEqual(len(self.rows), len(YEARS))
        self.assertTrue(all(len(row) == 12 for row in self.rows))
        self.assertEqual(self.report["fixture_sha256"], DIGEST)
        self.assertEqual(self.report["trees_per_batch"], math.comb(22, 11) // 12)

    def test_read_back_hex_sums(self):
        exact = [float(sum(map(Fraction, row))) for row in self.rows]
        for key, values in self.report["outputs_hex"].items():
            errors = [
                abs(float.fromhex(y) - x) / math.ulp(x)
                for x, y in zip(exact, values, strict=True)
            ]
            self.assertEqual(
                self.report["kernels"][key]["correctly_rounded"], errors.count(0)
            )
            self.assertEqual(self.report["kernels"][key]["max_ulp"], max(errors))
            self.assertEqual(
                self.report["kernels"][key]["different_years"],
                [y for y, e in zip(YEARS, errors, strict=True) if e],
            )

    def test_prefix_metadata(self):
        for key, series in self.report["all_years"].items():
            self.assertEqual(len(series), len(YEARS))
            self.assertEqual(series, sorted(series, reverse=True))
            self.assertEqual(series[7], self.report["compatible"][key][0])
        self.assertEqual(self.report["all_years"]["numpy.sum"][-1], 12)
        self.assertEqual(self.report["all_years"]["torch.sum"].index(0) + 1990, 2005)
        self.assertEqual(self.report["all_years"]["math.fsum"].index(0) + 1990, 2020)

    def test_timings(self):
        for group in self.report["timings"].values():
            for method in group.values():
                self.assertEqual(len(method["ns"]), 8)
                self.assertEqual(statistics.median(method["ns"]), method["median_ns"])


class BiennialTests(unittest.TestCase):
    def test_integer_reconstruction(self):
        from field.scale import check_integer, paired_rows, split

        archive = json.loads((HERE / "scale-arm64.json").read_text())
        self.assertEqual(archive["fixture_sha256"], DIGEST)
        self.assertEqual(archive["trees_per_long_panel"], math.comb(46, 23) // 24)
        rows = paired_rows()
        targets = {
            name: list(map(float.fromhex, vector))
            for name, vector in archive["outputs_hex"].items()
        }
        self.assertEqual(
            targets["math.fsum"], [float(sum(map(Fraction, row))) for row in rows]
        )
        reports = []
        for i, panel in enumerate(archive["panels"]):
            self.assertEqual(panel["start_year"], 1990 + 4 * i)
            reports.append(
                {
                    name: {
                        "compatible_count": count,
                        "searched": archive["trees_per_long_panel"],
                        "root_signatures": panel["root_signatures"],
                    }
                    for name, count in panel["matches"].items()
                }
            )
        check_integer(split(rows, targets, 2), reports)
        for timings in archive["timings"].values():
            for method in timings.values():
                self.assertEqual(len(method["ns"]), 12)
                self.assertEqual(method["median_ns"], statistics.median(method["ns"]))

    def test_reject_inexact_conversion(self):
        from field.scale import on_lattice

        for value in (-0.1, 0.1, 2**17):
            with self.assertRaises(ValueError):
                on_lattice(value)
