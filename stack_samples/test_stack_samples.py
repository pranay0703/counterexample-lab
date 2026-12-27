import json
import unittest
from itertools import product
from pathlib import Path

from stack_samples import ambiguity, analyze, timelines, winners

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


class PolicyTests(unittest.TestCase):
    def test_every_path(self):
        result = analyze(DEMO)
        self.assertEqual(result["fixed"], (1, 2, 4, 5))
        self.assertEqual(result["adaptive_depth"], 3)
        for path in timelines(DEMO):
            node = result["policy"]
            used = []
            while "tick" in node:
                t = node["tick"]
                self.assertNotIn(t, used)
                used.append(t)
                node = next(
                    b["then"] for b in node["branches"] if b["stack"] == path[t]
                )
            self.assertLessEqual(len(used), 3)
            self.assertEqual(node["hot"], winners(path))

    def test_each_fixed_tick_needed(self):
        for drop in DEMO["available"]:
            kept = [t for t in DEMO["available"] if t != drop]
            a, b = analyze(DEMO | {"available": kept})["impossible"]
            self.assertNotEqual(a["hot"], b["hot"])
            for t in kept:
                self.assertEqual(a["stacks"][t], b["stacks"][t])

    def test_no_probe_required(self):
        observed = [list(s) for s in timelines(DEMO)[0]]
        result = analyze(DEMO | {"period": 1, "samples": observed, "available": []})
        self.assertEqual(result["adaptive_depth"], 0)
        self.assertEqual(result["fixed"], ())

    def test_malformed_ticks(self):
        for ticks in [[1, 1], [-1], [True], [7]]:
            with self.assertRaises(ValueError):
                analyze(DEMO | {"available": ticks})


class SamplingGaps(unittest.TestCase):
    def test_ten_independent_call_or_stay_choices_reach_limit_exactly(self):
        # Each two-edge interval must contain one stay and one push or pop.
        spec = {
            "ticks": 21,
            "period": 2,
            "root": "r",
            "calls": {"r": ["r"]},
            "entries": {"r": 6},
            "samples": [["r"] * (1 + i % 2) for i in range(11)],
        }
        self.assertEqual(len(timelines(spec)), 1024)
        with self.assertRaisesRegex(ValueError, "1,024"):
            timelines(
                spec
                | {"ticks": 12, "entries": {"r": 4}, "period": 12, "samples": [["r"]]}
            )

    def test_rare_deep_sample_forces_exact_entry_order(self):
        names = list("abcdefgh")
        target = names + list("abcd")
        spec = {
            "ticks": 23,
            "period": 11,
            "root": "a",
            "calls": {n: names for n in names},
            "entries": {n: target.count(n) for n in names},
            "samples": [["a"], target, ["a"]],
        }
        path = tuple(tuple(target[:n]) for n in [*range(1, 13), *range(11, 0, -1)])
        self.assertEqual(timelines(spec), [path])
        self.assertEqual(timelines(spec | {"entries": spec["entries"] | {"a": 1}}), [])

    def test_crossing_between_siblings_requires_a_return(self):
        spec = {
            "ticks": 5,
            "period": 1,
            "root": "r",
            "calls": {"r": ["a", "b"], "a": [], "b": []},
            "entries": {"r": 1, "a": 1, "b": 1},
            "samples": [["r"], ["r", "a"], ["r", "b"], ["r"], ["r"]],
        }
        self.assertEqual(timelines(spec), [])


class Partitions(unittest.TestCase):
    def test_noncontiguous_groups_and_fixed_ties(self):
        from stack_samples import plan

        r, x, y = ("r",), ("r", "x"), ("r", "y")
        paths = [(r, v, v, v, r) for v in (x, y, x, y)]
        result = plan(paths, [0, 1, 2, 3, 4])
        self.assertEqual(result["fixed"], (1,))
        self.assertEqual(result["adaptive_depth"], 1)
        self.assertEqual(result["policy"]["tick"], 1)
        self.assertEqual([b["stack"] for b in result["policy"]["branches"]], [x, y])

    def test_equal_labels_need_no_distinction(self):
        from stack_samples import plan

        r, x, y = ("r",), ("r", "x"), ("r", "y")
        result = plan([(r, v, r) for v in (x, y)], [])
        self.assertEqual(
            result, {"fixed": (), "adaptive_depth": 0, "policy": {"hot": ("r",)}}
        )
