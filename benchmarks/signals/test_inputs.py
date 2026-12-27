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
