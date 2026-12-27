import json
import unittest
from pathlib import Path

from tzprobe import fingerprint

HERE = Path(__file__).parent


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.panel = json.loads((HERE / "panel.json").read_text())

    def test_minimal(self):
        result = fingerprint(self.panel, HERE)
        self.assertEqual(result["chosen"], (0, 1, 2))
        self.assertEqual(result["indistinguishable"], [])
        self.assertEqual(result["pairs_separated"][3], [])
        for i in range(3):
            copy = self.panel.copy()
            copy["probes"] = [p for j, p in enumerate(self.panel["probes"]) if i != j]
            self.assertTrue(fingerprint(copy, HERE)["indistinguishable"])

    def test_gap_fold_and_normal(self):
        observations = fingerprint(self.panel, HERE)["observations"]
        self.assertEqual(list(map(len, observations["2022a"][0])), [0, 1])
        self.assertEqual(list(map(len, observations["2024b"][1])), [2, 1])

    def test_empty_fingerprint(self):
        self.panel["probes"] = self.panel["probes"][3:]
        result = fingerprint(self.panel, HERE)
        self.assertEqual(result["chosen"], ())
        self.assertEqual(result["indistinguishable"], [list(self.panel["releases"])])

    def test_offset_rejected(self):
        self.panel["probes"][0]["start"] += "Z"
        with self.assertRaises(ValueError):
            fingerprint(self.panel, HERE)

    def test_lost_series_exposes_specific_pairs(self):
        r = fingerprint(self.panel, HERE, tolerate_loss=True)
        self.assertIsNone(r["chosen"])
        self.assertIsNone(r["observations"])
        self.assertEqual(
            [(e["releases"], e["only_probe"]) for e in r["fragile_pairs"]],
            [
                (("2022a", "2023c"), 0),
                (("2023c", "2024b"), 1),
                (("2024b", "2025b"), 2),
            ],
        )

    def test_redundant_observations_survive_each_loss(self):
        # Start one week earlier and include all the previous occurrences.
        # The second series is a separate observation channel for the same rule.
        from datetime import datetime, timedelta
        from itertools import combinations

        probes = self.panel["probes"]
        for probe in probes[:3]:
            start = datetime.fromisoformat(probe["start"]) - timedelta(weeks=1)
            probes.append(
                probe | {"start": start.isoformat(), "weeks": probe["weeks"] + 1}
            )
        result = fingerprint(self.panel, HERE, tolerate_loss=True)
        self.assertEqual(result["chosen"], (0, 1, 2, 4, 5, 6))
        self.assertEqual(result["fragile_pairs"], [])
        for a, b in combinations(result["observations"].values(), 2):
            for lost in range(6):
                self.assertNotEqual(a[:lost] + a[lost + 1 :], b[:lost] + b[lost + 1 :])

    def test_unseparable_pairs_do_not_demand_redundancy(self):
        self.panel["probes"] = self.panel["probes"][3:]
        r = fingerprint(self.panel, HERE, tolerate_loss=True)
        self.assertEqual(r["chosen"], ())
        self.assertEqual(r["fragile_pairs"], [])
        self.assertEqual(r["indistinguishable"], [list(self.panel["releases"])])

    def test_overlap_and_repeated_masks_preserve_lexicographic_optimum(self):
        from datetime import datetime, timedelta
        from random import Random

        rng = Random(933)
        for _ in range(30):
            probes = []
            for _ in range(10):
                probe = rng.choice(self.panel["probes"])
                start = datetime.fromisoformat(probe["start"]) - timedelta(
                    weeks=rng.randrange(4)
                )
                probes.append(probe | {"start": start.isoformat(), "weeks": 5})
            panel = self.panel | {"probes": probes}
            for loss in (False, True):
                self.assertEqual(
                    fingerprint(panel, HERE, tolerate_loss=loss),
                    fingerprint(panel, HERE, tolerate_loss=loss, reuse=False),
                )

    def test_reuse_never_crosses_release_boundary(self):
        from unittest.mock import patch

        from tzprobe import instants

        panel = self.panel | {"probes": [self.panel["probes"][0]] * 8}
        with patch("tzprobe.instants", wraps=instants) as calls:
            self.assertEqual(
                fingerprint(panel, HERE, tolerate_loss=True)["chosen"], (0, 1)
            )
        self.assertEqual(calls.call_count, 8)
