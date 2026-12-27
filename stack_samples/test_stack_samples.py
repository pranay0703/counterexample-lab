import json
import unittest
from itertools import product
from pathlib import Path

from stack_samples import ambiguity, timelines, winners

DEMO = json.loads(Path(__file__).with_name("profile.json").read_text())


class InferenceTests(unittest.TestCase):
    def test_unique_winners_and_ties(self):
        paths = timelines(DEMO)
        self.assertEqual(len(paths), 6)
        report = ambiguity(paths)
        self.assertEqual(
            report["hot_sets"], [("layout",), ("render",), ("layout", "render")]
        )
        for w in report["witnesses"]:
            self.assertEqual([list(s) for s in w["stacks"][::3]], DEMO["samples"])
            self.assertEqual(sum(w["exclusive"].values()), 7)
            self.assertEqual(len(w["hot"]), 1)

    def test_independent_stack_depth_oracle(self):
        # For a chain, the depth vector determines all frames. Check every
        # vector directly, without the solver's entry-count pruning.
        expected = set()
        chain = ("render", "layout", "wrap")
        for depths in product([1, 2, 3], repeat=7):
            if depths[::3] != (1, 2, 1):
                continue
            edges = list(zip(depths[:-1], depths[1:], strict=True))
            if any(abs(a - b) > 1 for a, b in edges):
                continue
            if edges.count((1, 2)) == edges.count((2, 3)) == 1:
                expected.add(tuple(chain[:d] for d in depths))
        self.assertEqual(set(timelines(DEMO)), expected)

    def test_recursion(self):
        spec = {
            "ticks": 3,
            "period": 2,
            "root": "x",
            "calls": {"x": ["x"]},
            "entries": {"x": 2},
            "samples": [["x"], ["x"]],
        }
        self.assertEqual(timelines(spec), [(("x",), ("x", "x"), ("x",))])
        self.assertEqual(winners(timelines(spec)[0]), ("x",))

    def test_inconsistent_samples(self):
        bad = DEMO | {"entries": DEMO["entries"] | {"layout": 0}}
        self.assertEqual(timelines(bad), [])

    def test_malformed(self):
        for bad in [
            {"ticks": 30},
            {"period": True},
            {"calls": {"render": ["missing"]}},
            {"samples": []},
        ]:
            with self.assertRaises(ValueError):
                timelines(DEMO | bad)
