import json
import unittest
from pathlib import Path

from save_recovery import analyze, crashes, synthesize


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(Path(__file__).with_name("rotating.json").read_text())
        self.worlds = list(crashes(self.spec))

    def check(self, *indices):
        return analyze(self.spec, self.worlds, sum(1 << i for i in indices))

    def test_observation_collision(self):
        result = self.check(2, 3)["conflict"]
        self.assertEqual(result["visible"]["pointer"], "right")
        self.assertEqual(
            [c["legal_reads"] for c in result["cuts"]], [["right"], ["left"]]
        )
        self.assertEqual([c["acknowledged"] for c in result["cuts"]], [1, 2])

    def test_no_legal_read(self):
        self.assertEqual(self.check()["conflict"]["cuts"][0]["legal_reads"], [])

    def test_decoder_handles_every_remaining_cut(self):
        table = self.check(2, 3, 4)
        self.assertEqual(table["crashes"], 13)
        self.assertEqual(len(table["decoder"]), 2)
        for c in self.worlds:
            if not c.excluded_by & 28:
                self.assertIn(c.visible[-1], c.eligible)

    def test_partial_save_observable_before_flush(self):
        # Group-flushing after publishing the pointer can expose stale left data.
        failure = self.check(2, 5)["conflict"]
        self.assertIn(2, [c["pending"] for c in failure["cuts"]])

    def test_duplicate_write_rejected(self):
        self.spec["saves"][0].append(["right", "full"])
        with self.assertRaises(ValueError):
            list(crashes(self.spec))


def brute_force(spec):
    """Independent oracle for rotating.json. Try every decoder, plan and flush race."""
    from itertools import product

    # Each slot is (generation, label). Enumerate every subset of dirty slots
    # reaching disk before each mandatory flush, instead of interval products.
    def safe(selected, decoder):
        latest = {k: (0, v) for k, v in spec["initial"].items()}
        states = [latest.copy()]
        writes = 0

        def ok(state, accepted):
            return state[decoder[state["pointer"][1]]][0] in accepted

        for g, save in enumerate(spec["saves"], 1):
            for slot, label in save:
                writes += 1
                latest[slot] = (g, label)
                versions = set()
                for state in states:
                    for flags in product((0, 1), repeat=3):
                        durable = {
                            k: latest[k] if advance else state[k]
                            for k, advance in zip(latest, flags, strict=True)
                        }
                        if not ok(durable, (g - 1, g)):
                            return False
                        for i in selected:
                            b = spec["barriers"][i]
                            if b["after"] == writes:
                                for key in b["flush"]:
                                    durable[key] = latest[key]
                        versions.add(tuple(durable.items()))
                states = list(map(dict, versions))
            if not all(ok(state, (g,)) for state in states):
                return False
        return True

    slots = spec["readable"]
    choices = [
        dict(zip(slots, values, strict=True)) for values in product(slots, repeat=2)
    ]
    for selection in product((0, 1), repeat=len(spec["barriers"])):
        indices = [i for i, bit in enumerate(selection) if bit]
        if any(safe(indices, decoder) for decoder in choices):
            yield (
                sum(spec["barriers"][i]["cost"] for i in indices),
                len(indices),
                indices,
            )


class SynthesisTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(Path(__file__).with_name("rotating.json").read_text())

    def test_all_plans_against_alternate_simulator(self):
        worlds = list(crashes(self.spec))
        oracle = list(brute_force(self.spec))
        expected = {tuple(idx) for _, _, idx in oracle}
        for mask in range(64):
            chosen = tuple(i for i in range(6) if mask & (1 << i))
            self.assertEqual(
                "decoder" in analyze(self.spec, worlds, mask), chosen in expected
            )
        report = synthesize(self.spec)
        self.assertEqual(
            (report["cost"], len(report["selected"]), report["selected"]), min(oracle)
        )
        self.assertEqual(report["selected"], [2, 3, 4])
        self.assertEqual(
            [drop["without"] for drop in report["drop_tests"]], report["selected"]
        )

    def test_even_all_fences_cannot_reveal_opaque_data(self):
        self.spec["saves"][1][1][1] = "right"
        r = synthesize(self.spec)
        self.assertEqual(r["status"], "impossible")
        self.assertEqual(r["even_with_all"]["blocking_barriers"], [])
        self.assertEqual(len(r["even_with_all"]["cuts"]), 2)

    def test_tie_break_by_barrier_indices(self):
        self.spec["barriers"].append(self.spec["barriers"][2])
        self.assertEqual(synthesize(self.spec)["selected"], [2, 3, 4])
