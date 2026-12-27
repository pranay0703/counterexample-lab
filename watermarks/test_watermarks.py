import json
import unittest
from pathlib import Path

from watermarks import Stream, attainable

DEMO = Path(__file__).with_name("delayed.json")


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(DEMO.read_text())
        self.stream = Stream(self.spec)

    def test_joint_outputs(self):
        report = attainable(self.stream, self.stream.schedules())
        self.assertEqual(report["schedules"], 56)
        self.assertEqual(report["lossless"], 4)
        counts = {row["witness"]["totals"]: row["count"] for row in report["outputs"]}
        self.assertEqual(
            counts, {(0, 0): 30, (0, 3): 5, (2, 3): 1, (5, 0): 4, (5, 3): 12, (7, 3): 4}
        )
        for i, bound in enumerate(report["bounds"]):
            for key, func in (("min", min), ("max", max)):
                result = self.stream.replay(bound[key]["order"])
                self.assertEqual(result.totals[i], func(k[i] for k in counts))

    def test_idle_resume_cannot_rewind(self):
        trace = []
        run = self.stream.replay(
            "pause advance back high low refund first last".split(), trace
        )
        self.assertEqual([row["watermark"] for row in trace], [0] + [20] * 7)
        self.assertEqual(run.lost, ("high", "low", "refund"))

    def test_end_exclusive_and_negative_value(self):
        spec = {
            "ends": [5, 10],
            "producers": {
                "a": [["x", "mark", 5], ["y", "data", 5, -4], ["z", "data", 4, 8]]
            },
        }
        run = Stream(spec).schedules()[0]
        self.assertEqual(run.totals, (0, -4))
        self.assertEqual(run.lost, ("z",))

    def test_base_dependencies(self):
        self.spec["before"] = [["last", "advance"]]
        self.assertEqual(len(Stream(self.spec).schedules()), 1)
        self.spec["before"].append(["high", "pause"])
        with self.assertRaisesRegex(ValueError, "cyclic"):
            Stream(self.spec).schedules()

    def test_reject_invalid_sequences(self):
        with self.assertRaises(ValueError):
            self.stream.replay(list(reversed(self.stream.events)))
        self.spec["producers"]["orders"].append(["earlier", "mark", 12])
        with self.assertRaises(ValueError):
            Stream(self.spec)
