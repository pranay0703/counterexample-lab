"""Recompute archive structure and workload answers without a timing gate."""

import json
import unittest
from statistics import median

from cases import HERE
from marginals import inputs
from order_statistics import oracle


class MarginalResults(unittest.TestCase):
    def test_archives(self):
        batches = inputs()
        expected = {}
        for key, specs in batches.items():
            counts = [oracle(s) for s in specs]
            expected[key] = (
                sum(len(d) for _, d in counts),
                sum(x > 0 for _, d in counts for x in d.values()),
                sum(n for n, _ in counts),
            )
        expected["one_launch"] = expected["eight_triples"]
        for suffix, size in (("", 4), ("-replay", 5), ("-batch", 6)):
            path = HERE / f"marginals{suffix}-arm64.json"
            results = json.loads(path.read_text())["results"]
            self.assertEqual(set(results), set(list(expected)[:size]))
            for key, row in results.items():
                with self.subTest(archive=path.name, batch=key):
                    self.assertEqual(
                        (row["records"], row["at_risk"], row["schedules"]),
                        expected[key],
                    )
                    self.assertEqual(set(row["ns"]), {"marginals", "losses"})
                    for mode, samples in row["ns"].items():
                        self.assertEqual(len(samples), 16)
                        self.assertGreater(min(samples), 0)
                        self.assertEqual(median(samples), row["median_ns"][mode])
