import json
import unittest
from statistics import median

from run import CASES, HERE, catalog, measure, metapages, newlines, revisions


class StorageWorkloads(unittest.TestCase):
    def test_archive_and_order_balance(self):
        saved = json.loads((HERE / "macos-arm64.json").read_text())["results"]
        self.assertEqual(saved.keys(), CASES.keys())
        for record in saved.values():
            for name, samples in record["ns"].items():
                self.assertEqual(len(samples), record["rounds"])
                self.assertGreater(min(samples), 0)
                self.assertEqual(median(samples), record["median_ns"][name])
        order = []

        def setup():
            return {n: lambda n=n: order.append(n) for n in ("a", "b", "c")}, {}

        measure(setup, 6)
        self.assertEqual(len({tuple(order[i : i + 3]) for i in range(3, 21, 3)}), 6)
        with self.assertRaises(RuntimeError):
            measure(lambda: ({"a": lambda: True, "b": lambda: False}, {}), 0)

    def test_git_export(self):
        runners, summary = revisions.prepare()
        self.assertEqual(summary["refreshed_tables"], 138)
        self.assertEqual(summary["cuts"], 97)
        self.assertEqual(runners["incremental"](), runners["full_scan"]())

    def test_real_catalog_queries(self):
        specs = list(catalog.queries())
        self.assertEqual(len(specs), 15)
        self.assertEqual(sum(len(s["tables"]["events"]["rows"]) for s in specs), 149)
        spec = specs[0]
        self.assertEqual(
            catalog.reduce_fixture(spec), catalog.reduce_fixture(spec, prune=False)
        )

    def test_update_isolates_the_cascade(self):
        runners, summary = catalog.prepare_rollout()
        self.assertEqual(runners["backup"](), runners["seed_sql"]())
        self.assertEqual(summary["failing_prefixes"], 33)
        fixed = catalog.rollout()
        for pair in fixed["operations"].values():
            pair["old"] = [pair["new"][0]]
        self.assertEqual(catalog.handoffs(fixed, 3, fork=True)["failing_prefixes"], 0)

    def test_meta_visibility(self):
        trace = [[0, 0], [0, 1], [2, 1], [2, 3], [4, 3]]
        for visible, total in [(True, 1296), (False, 0)]:
            report = metapages.portfolio(metapages.protocol(trace, visible))
            self.assertEqual(report["safe_plans"], total)
        with self.assertRaises(ValueError):
            metapages.protocol([[0, 0], [1, 1]], True)

    def test_reporting_upgrade(self):
        self.assertEqual(
            [newlines.compile_counts(s)[0] for s in newlines.projections()], [8, 5, 2]
        )
        newlines.audit_decoder(next(newlines.projections()))
