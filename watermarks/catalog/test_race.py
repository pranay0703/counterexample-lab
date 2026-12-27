import json
import unittest
from math import factorial
from statistics import median

from cases import HERE
from race import inputs
from test_cases import drops


class NativeRace(unittest.TestCase):
    def test_archives_independent_recount(self):
        for hourly, filename in (
            (False, "race-arm64.json"),
            (True, "hourly-arm64.json"),
        ):
            archive = json.loads((HERE / filename).read_text())["workloads"]
            for name, batch in inputs(hourly=hourly):
                trial = archive[name]
                for row, spec in zip(trial["counts"], batch, strict=True):
                    streams = list(spec["producers"].values())
                    n = len(streams[0])
                    frontier = min(p[1][2] for p in streams)
                    expected = [factorial(3 * n) // factorial(n) ** 3]
                    for p in streams:
                        for i, (_, kind, when, *_) in enumerate(p):
                            if kind == "data":
                                expected.append(
                                    drops(i, n) if i > 1 and when < frontier else 0
                                )
                    self.assertEqual(row, expected)
                for mode in ("resident", "cold"):
                    timing = trial[mode]
                    for method, samples in timing["ns"].items():
                        self.assertEqual(len(samples), 16)
                        self.assertEqual(
                            median(samples) / timing["batches"],
                            timing["median_ns_per_batch"][method],
                        )
