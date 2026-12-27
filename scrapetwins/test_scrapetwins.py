import unittest
from itertools import product

from scrapetwins import DEMO, analyze, record


class ScrapeTests(unittest.TestCase):
    def test_cumulative_counts_reset_and_inclusive_bucket(self):
        rows = record([1, 2, 7, 0], {3}, [1, 2, 4], [2, 6])
        self.assertEqual(rows, ((1, 1, 1, 1), (2, 3, 2, 2), (1, 7, 0, 0)))

    def test_demo_frontier_and_drop_certificates(self):
        result = analyze(DEMO)
        self.assertEqual(result["base"]["witness"]["requests"], 1)
        self.assertEqual(result["histories"], 625)
        self.assertEqual(
            [(p["counters"], p["values_read"]) for p in result["frontier"]],
            [(3, 12), (4, 8)],
        )
        for plan in result["frontier"]:
            for drop in plan["drop_tests"]:
                reduced = dict(plan)
                field = drop["remove_from"]
                reduced[field] = [x for x in plan[field] if x != drop["value"]]
                witness = drop["witness"]
                for verdict in ("pass", "fail"):
                    h = witness[verdict]
                    self.assertEqual(max(h) > 2, verdict == "fail")
                    rows = record(h, {3}, reduced["scrapes"], reduced["buckets"])
                    self.assertEqual([list(r) for r in rows], witness["shared_rows"])

    def test_no_solution_even_with_sum_and_pre_reset_scrape(self):
        result = analyze(dict(DEMO, extra_buckets=[], extra_scrapes=[2]))
        self.assertEqual(result["frontier"], [])
        twin = result["impossible_even_with_all"]["witness"]
        self.assertEqual(twin["requests"], 4)
        self.assertEqual(twin["pass"], [0, 0, 2, 2])
        self.assertEqual(twin["fail"], [0, 0, 1, 3])

    def test_frontier_against_pairwise_oracle(self):
        for limit in (0, 1, 2, 3):
            spec = dict(
                DEMO,
                ticks=3,
                scrapes=[3],
                latencies=[1, 2, 3],
                extra_scrapes=[1, 2],
                extra_buckets=[1, 2],
                max_slow=limit,
            )
            histories = list(product(range(4), repeat=3))
            good = [h for h in histories if h.count(3) <= limit]
            bad = [h for h in histories if h.count(3) > limit]
            costs = set()
            for w, x, y, z in product((False, True), repeat=4):
                times = [3] + [i for i, f in enumerate([w, x], 1) if f]
                bins = [5] + [i for i, f in enumerate([y, z], 1) if f]

                def readings(h, times=times, bins=bins):
                    return tuple(
                        (
                            sum(v > 0 for v in segment),
                            sum(segment),
                            *[sum(0 < v <= bound for v in segment) for bound in bins],
                        )
                        for segment in [h[2:3] if t == 3 else h[:t] for t in times]
                    )

                if not any(readings(a) == readings(b) for a in good for b in bad):
                    costs.add((2 + len(bins), (2 + len(bins)) * len(times)))
            expected = {
                (a, b)
                for a, b in costs
                if not any(c <= a and d <= b and (a, b) != (c, d) for c, d in costs)
            }
            result = analyze(spec)
            self.assertEqual(
                expected,
                {(p["counters"], p["values_read"]) for p in result["frontier"]},
            )

    def test_reject_resource_exhaustion_and_duplicate_scrapes(self):
        for change in ({"ticks": 12}, {"extra_scrapes": [4]}, {"latencies": [True]}):
            with self.assertRaises(ValueError):
                analyze(dict(DEMO, **change))
