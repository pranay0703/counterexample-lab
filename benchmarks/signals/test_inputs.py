import json
import unittest
from decimal import Decimal
from fractions import Fraction

import inputs


class Traces(unittest.TestCase):
    def test_each_value_reaches_both_models(self):
        heights = inputs.readings()
        self.assertEqual((min(heights), max(heights)), (-93, 1920))
        levels = [v for _, block in inputs.water_windows() for v in block]
        self.assertEqual(levels, heights)
        for spec, _held in inputs.water_windows():
            self.assertEqual(len(spec["candidates"]), 53)
            self.assertEqual(
                set(spec["candidates"]) | {i for i, _ in spec["samples"]},
                set(range(60)),
            )
        bins = [v for _, block in inputs.low_water() for v in block]
        self.assertEqual(bins, [(x + 150) // 150 for x in heights])
        for spec, held in inputs.low_water():
            for a, b, m in spec["means"]:
                self.assertEqual(
                    m, int(Fraction(sum(held[a:b]), b - a) + Fraction(1, 2))
                )

    def test_roundtrip(self):
        (raw, _), (projected, spec) = list(inputs.sheets())
        self.assertEqual(len(raw.splitlines()), 241)
        self.assertEqual(len(spec["pipelines"]), 16)
        self.assertEqual(len(spec["questions"]), 16)
        self.assertEqual(
            [
                Decimal(row.decode().split(";")[0]) * 1000
                for row in projected.splitlines()
            ],
            inputs.readings(),
        )

    def test_trace_shape(self):
        expected = {"read_bytes": 14, "read_text": 9, "write": 12, "write_sorted": 14}
        for name, spec, trace in inputs.profiles():
            self.assertEqual(len(trace), expected.pop(name))
            self.assertEqual(trace[0], trace[-1])
            self.assertEqual([list(stack) for stack in trace[::3]], spec["samples"])
            self.assertEqual(json.loads(json.dumps(spec)), spec)
        self.assertEqual(expected, {})


class PublishedTrials(unittest.TestCase):
    def test_archives(self):
        from statistics import median

        for name, n in [("initial-arm64.json", 6), ("macos-arm64.json", 24)]:
            saved = json.loads((inputs.HERE / name).read_text())
            self.assertEqual(saved["station_sha256"], inputs.DIGEST)
            self.assertEqual(saved["rounds"], n)
            for key in ("outage", "exposure", "stack_samples", "sumfork"):
                trial = saved[key]
                for method, samples in trial["samples_ns"].items():
                    self.assertEqual(len(samples), n)
                    self.assertGreater(min(samples), 0)
                    self.assertEqual(trial["median_ns"][method], median(samples))
            self.assertEqual(saved["exposure"]["candidates"], 212)
            self.assertEqual(
                saved["stack_samples"]["operations"]["read_bytes"], [81, 8, 7]
            )
            self.assertEqual(saved["sumfork"]["worlds"], [4, 16])
            self.assertEqual(sum(v[0] for v in saved["outage"]["windows"]), 349945)

    def test_every_question_subset(self):
        import sys
        from itertools import combinations

        sys.path.insert(0, str(inputs.ROOT / "sumfork"))
        self.addCleanup(sys.path.pop, 0)
        import sumfork

        for payload, spec in inputs.sheets():
            result = sumfork.analyze(payload, spec)
            costs = [q["cost"] for q in spec["questions"]]
            best = None
            for n in range(len(costs) + 1):
                for subset in combinations(range(len(costs)), n):
                    key = sum(costs[i] for i in subset), n, list(subset)
                    if best is not None and key >= best:
                        continue
                    seen = {}
                    for world in result["worlds"]:
                        signature = tuple(world["answers"][i] for i in subset)
                        if seen.setdefault(signature, world["sum"]) != world["sum"]:
                            break
                    else:
                        best = key
            self.assertEqual(best[2], result["plan"]["chosen"])
            self.assertEqual(best[0], result["plan"]["cost"])
