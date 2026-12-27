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
        for name, spec in cases():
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
