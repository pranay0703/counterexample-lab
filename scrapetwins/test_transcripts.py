import json
import unittest
from decimal import Decimal
from pathlib import Path

from lighthouse.derive import DIGESTS, aggregate, durations
from observed import analyze, replay


class RecordedInputs(unittest.TestCase):
    def test_scrapes_and_held_out_slow_count(self):
        totals = [0] * 4
        for name in DIGESTS:
            data = json.loads(
                (Path(__file__).parent / "lighthouse" / (name + ".json")).read_text()
            )
            actual = data.pop("observed_slow")
            report = analyze(data)
            self.assertTrue(replay(data, report))
            self.assertLessEqual(report["min_slow"], actual)
            self.assertLessEqual(actual, report["max_slow"])
            for i, key in enumerate(("requests", "min_slow", "max_slow")):
                totals[i] += report[key]
            totals[3] += actual
        self.assertEqual(totals, [945, 162, 416, 298])

    def test_redirect_uses_last_request_and_failed_responses_ignored(self):
        def start(r, t, url="https://example.invalid/"):
            return {
                "method": "Network.requestWillBeSent",
                "params": {
                    "requestId": r,
                    "request": {"url": url},
                    "timestamp": Decimal(t),
                },
            }

        def end(r, t, kind="Finished"):
            return {
                "method": "Network.loading" + kind,
                "params": {"requestId": r, "timestamp": Decimal(t)},
            }

        events = [
            start(1, "0"),
            start(1, "1"),
            start(2, "1.1"),
            start(3, "0", "data:,abc"),
            start(4, "0"),
            end(4, "0.2", "Failed"),
            end(4, "0.7"),
            end(3, "1"),
            end(1, "1.2005"),
            end(2, "1.15"),
        ]
        self.assertEqual(durations(events), [50, 201])

    def test_partial_window_and_boundary(self):
        data = aggregate([150] * 16 + [151])
        self.assertEqual([row[0] for row in data["rows"]], [16, 17])
        self.assertEqual(data["observed_slow"], 1)
