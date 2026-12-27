import json
import unittest
from pathlib import Path

from watermarks import Stream, attainable, plan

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


class FenceTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(DEMO.read_text())
        self.stream = Stream(self.spec)
        self.runs = self.stream.schedules()
        self.fences = self.spec["fences"]

    def test_every_plan_against_rebuilt_dag(self):
        result = plan(self.stream, self.runs, self.fences)
        feasible = []
        cyclic = 0
        for mask in range(128):
            chosen = [i for i in range(7) if mask & (1 << i)]
            altered = self.spec | {"before": [self.fences[i][:2] for i in chosen]}
            dag = Stream(altered)
            runs = [dag.replay(order) for order in dag.orders()]
            if not runs:
                cyclic += 1
            elif all(not run.lost for run in runs):
                feasible.append(
                    (sum(self.fences[i][2] for i in chosen), len(chosen), chosen)
                )
        self.assertEqual(result["plans"]["cyclic"], cyclic)
        self.assertEqual(result["plans"]["lossless"], len(feasible))
        self.assertEqual(min(feasible), (4, 2, [0, 1]))
        self.assertEqual(result["selected"], [0, 1])
        for drop in result["drop_tests"]:
            run = self.stream.replay(drop["loss"]["order"])
            self.assertTrue(run.lost)
            a, b, _ = self.fences[1 - drop["without"]]
            self.assertLess(run.order.index(a), run.order.index(b))

    def test_maximal_conflicts_cover_every_order(self):
        fences = self.fences[3:6]
        result = plan(self.stream, self.runs, fences)
        self.assertEqual(result["status"], "impossible")

        def satisfied(run):
            return {
                i
                for i, (a, b, _) in enumerate(fences)
                if run.order.index(a) < run.order.index(b)
            }

        covers = []
        for row in result["maximal_conflicts"]:
            run = self.stream.replay(row["loss"]["order"])
            self.assertTrue(run.lost)
            self.assertEqual(satisfied(run), set(row["satisfied"]))
            covers.append(satisfied(run))
        self.assertTrue(
            all(any(satisfied(run) <= m for m in covers) for run in self.runs)
        )

    def test_zero_sum_drops_count_as_loss(self):
        stream = Stream(
            {
                "ends": [5],
                "producers": {
                    "p": [["x", "mark", 5], ["y", "data", 4, 7], ["z", "data", 4, -7]]
                },
            }
        )
        self.assertEqual(plan(stream, stream.schedules(), [])["status"], "impossible")

    def test_empty_optimum(self):
        stream = Stream({"ends": [5], "producers": {"p": [["x", "data", 4, 1]]}})
        self.assertEqual(plan(stream, stream.schedules(), [])["cost"], 0)
