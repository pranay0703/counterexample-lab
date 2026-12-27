import csv
import unittest
from collections import Counter

from cases import HERE, WINDOW, cases, traces


class CatalogTests(unittest.TestCase):
    def test_projection(self):
        with (HERE / "2025-01-01.csv").open() as fp:
            records = list(csv.DictReader(fp))
        self.assertEqual(len(records), 149)
        self.assertEqual(len({r["id"] for r in records}), 149)
        self.assertEqual(set(records[0]), {"net", "id", "time", "updated"})

    def test_balanced_coverage(self):
        streams = traces()
        self.assertEqual(len(streams), 8)
        appearances = Counter()
        for _name, spec in cases():
            self.assertEqual(len(spec["producers"]), 3)
            self.assertEqual(spec["ends"][-1], 86400)
            for net, events in spec["producers"].items():
                appearances[net] += 1
                self.assertEqual(
                    [e[1] for e in events], ["data", "mark", "data", "data"]
                )
                self.assertEqual(events[1][2], events[0][2] // WINDOW * WINDOW)
        self.assertEqual(appearances, {n: 3 for n in streams})

    def test_nonmonotone_origins(self):
        rows = traces()["hv"]
        self.assertEqual(
            [row[0] for row in rows if row[1] == "data"],
            ["hv74581997", "hv74581702", "hv74581647"],
        )
        self.assertEqual(rows[1][2], 20 * 3600)
        self.assertGreater(rows[0][2], rows[2][2])


def drops(step, n=4):
    """Other two producers must have delivered at least two actions each."""
    from math import factorial

    def shuffles(a, b, c):
        return factorial(a + b + c) // (factorial(a) * factorial(b) * factorial(c))

    return sum(
        shuffles(step, j, k) * shuffles(n - 1 - step, n - j, n - k)
        for j in range(2, n + 1)
        for k in range(2, n + 1)
    )


class Measurements(unittest.TestCase):
    def test_recorded_marginals(self):
        import json
        from statistics import median

        raw = json.loads((HERE / "macos-arm64.json").read_text())
        for name, times in raw["samples_ns"].items():
            self.assertEqual(len(times), raw["repeats"])
            self.assertEqual(median(times), raw["median_ns"][name])
        for name, spec in cases():
            observed = raw["cases"][name]
            self.assertEqual(observed["orders"], 34650)
            # Count marker races with order statistics on identically sized
            # chains. All records at the same step below the global mark
            # have the same number of dropping orders by source symmetry.
            final = min(stream[1][2] for stream in spec["producers"].values())
            expected = {}
            for stream in spec["producers"].values():
                for i, (event, kind, time, *_) in enumerate(stream):
                    if kind == "data":
                        expected[event] = drops(i) if time < final else 0
            self.assertEqual(observed["dropped_orders"], expected)

    def test_crossover_marginals(self):
        import json
        from math import factorial
        from statistics import median

        from crossover import workload

        raw = json.loads((HERE / "crossover-macos-arm64.json").read_text())
        self.assertEqual([r["records_each"] for r in raw["sweep"]], list(range(1, 6)))
        for entry in raw["sweep"]:
            n = entry["records_each"] + 1
            producers = workload(n - 1)["producers"]
            self.assertEqual(list(producers), ["ak", "ci", "hv"])
            self.assertEqual(entry["schedules"], factorial(3 * n) // factorial(n) ** 3)
            final = min(stream[1][2] for stream in producers.values())
            expected = {}
            for stream in producers.values():
                self.assertEqual(len(stream), n)
                for i, (event, kind, time, *_) in enumerate(stream):
                    if kind == "data":
                        expected[event] = drops(i, n) if time < final else 0
            self.assertEqual(entry["dropped_orders"], expected)
            self.assertEqual(set(entry["samples_ns"]), {"go", "cpp"})
            for name, times in entry["samples_ns"].items():
                self.assertEqual(len(times), raw["repeats"])
                self.assertEqual(median(times), entry["median_ns"][name])

    def test_formula_archive(self):
        import json
        from statistics import median

        earlier = json.loads((HERE / "crossover-macos-arm64.json").read_text())
        raw = json.loads((HERE / "formula-macos-arm64.json").read_text())
        self.assertEqual(raw["repeats"], 6)
        for before, after in zip(earlier["sweep"], raw["sweep"], strict=True):
            for key in ("records_each", "schedules", "states", "dropped_orders"):
                self.assertEqual(before[key], after[key])
            self.assertEqual(set(after["samples_ns"]), {"cpp", "go", "formula"})
            for method, samples in after["samples_ns"].items():
                self.assertEqual(len(samples), 6)
                self.assertGreater(min(samples), 0)
                self.assertEqual(median(samples), after["median_ns"][method])

    def test_only_use_comparators_within_their_model(self):
        from compare import encoded
        from crossover import workload

        with self.assertRaises(ValueError):
            encoded(workload(2))
        with self.assertRaises(ValueError):
            encoded(workload(3) | {"dependencies": [["a", "b"]]})
        misaligned = workload(3)
        misaligned["producers"]["ci"][1][2] += 1
        with self.assertRaises(ValueError):
            encoded(misaligned)
