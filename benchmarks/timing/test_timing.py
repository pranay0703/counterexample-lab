"""Independent checks of source selection and reported objective values."""

import json
import unittest
from itertools import combinations, product
from statistics import median

from compare import HERE, benchmark, joins
from derive import project


class TimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((HERE / "observations.json").read_text())
        cls.record = json.loads((HERE / "macos-arm64.json").read_text())

    def test_full_report_agreement_and_archive(self):
        actual = benchmark(0)["answers"]
        self.assertEqual(json.loads(json.dumps(actual)), self.record["answers"])
        for group in self.record["timings"].values():
            for method, samples in group["ns"].items():
                self.assertEqual(len(samples), 12)
                self.assertEqual(median(samples), group["median_ns"][method])

    def test_projection_redirection_and_failure(self):
        def event(kind, t):
            return {
                "method": "Network." + kind,
                "params": {
                    "timestamp": t,
                    "requestId": "r",
                    "request": {"url": "https://example.invalid/"},
                },
            }

        self.assertEqual(
            project(
                [
                    event("requestWillBeSent", 0),
                    event("loadingFailed", 1),
                    event("requestWillBeSent", 2),
                    event("requestWillBeSent", 3),
                    event("loadingFinished", 4),
                ]
            ),
            [[0, 1000]],
        )

    def test_double_entry_prices(self):
        regrets = []
        self.assertEqual(sum(len(w["flights"]) * 7 for w in self.data["january"]), 161)
        for week in self.data["january"]:
            for hour in (7, 8, 9, 10):
                options = [row[2:] for row in week["flights"] if row[1] >= hour * 60]
                # Compare each service to every other service on the same day.
                regrets.append(
                    min(
                        max(x - y for b in options for x, y in zip(a, b, strict=True))
                        for a in options
                    )
                )
        self.assertEqual(regrets, self.record["answers"]["regret_minutes"])

    def test_clock_outcomes_and_costs(self):
        records = self.data["spans_ms"]
        self.assertEqual(sum(map(len, records.values())), 945)
        answers = self.record["answers"]
        for spec, count, cost in zip(
            joins(records),
            answers["feasible_clocks"],
            answers["join_costs"],
            strict=True,
        ):
            times = spec["events"]
            wake = times["wake"][1]
            arrivals = []
            # Directly enumerate durations inside both measured buckets.
            for a, b in product(range(4), repeat=2):
                x, y = [
                    times[e][1] + lower + extra
                    for (e, _, lower, _), extra in zip(
                        spec["transit"], (a, b), strict=True
                    )
                ]
                if 0 <= wake - max(x, y) <= 3:
                    arrivals.append(
                        (
                            (wake - x, (wake - x) // 2, wake - y, (wake - y) // 2),
                            (x >= y, y >= x),
                        )
                    )
            self.assertEqual(len(arrivals), count)
            feasible = []
            for mask in product((0, 1), repeat=4):
                if all(
                    a == b
                    or any(on and v != w for on, v, w in zip(mask, x, y, strict=True))
                    for (x, a), (y, b) in combinations(arrivals, 2)
                ):
                    feasible.append(sum(mask) + mask[0] + mask[2])
            self.assertEqual(min(feasible), cost)

    def test_no_weekly_overlap_and_paired_completions(self):
        from datetime import datetime

        from sensitivity import benchmark as challenge
        from sensitivity import disjoint

        archive = json.loads((HERE / "sensitivity-arm64.json").read_text())
        self.assertEqual(
            json.loads(json.dumps(challenge(0)["answers"])), archive["answers"]
        )
        series = disjoint()["probes"]
        self.assertEqual(
            len(
                {
                    (p["zone"], datetime.fromisoformat(p["start"]).weekday())
                    for p in series
                }
            ),
            16,
        )
        self.assertEqual(archive["answers"]["costs"], {"0": 274, "3": 31, "4": 167})
        for group in archive["timings"].values():
            for method, samples in group["ns"].items():
                self.assertEqual(len(samples), 12)
                self.assertEqual(median(samples), group["median_ns"][method])
