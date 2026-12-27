import json
import unittest
from pathlib import Path

from join_timing import analyze, outcomes, readings, reconstruct, worlds

DEMO = json.loads(Path(__file__).with_name("checkout.json").read_text())


class ClockTests(unittest.TestCase):
    def test_independent_oracle(self):
        observed = {
            (w["corrections"]["stock"], w["corrections"]["card"]): w["last"]
            for w in worlds(DEMO)
        }
        expected = {}
        for x in range(-2, 3):
            for y in range(-2, 3):
                if abs(x - y) <= 1 and max(x, y) >= 0:
                    expected[x, y] = tuple(
                        name
                        for name, offset in [("card_sent", y), ("stock_sent", x)]
                        if offset == max(x, y)
                    )
        self.assertEqual(observed, expected)
        self.assertEqual(len(outcomes(worlds(DEMO))), 3)

    def test_replay(self):
        for w in worlds(DEMO):
            self.assertEqual(reconstruct(DEMO, w["corrections"]), w)

    def test_replay_rejects_out_of_domain_coordinates(self):
        # Uniformly shifting every clock leaves all differences intact.
        # The reference clock still makes this an illegal certificate.
        valid = {"front": 0, "stock": 0, "card": 0}
        for invalid in (
            dict.fromkeys(valid, 1),
            valid | {"stock": False},
            valid | {"card": 0.0},
            valid | {"other": 1},
            {"front": 0},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                reconstruct(DEMO, invalid)
        # Inside the domains, inconsistent transit evidence is a normal miss.
        self.assertIsNone(reconstruct(DEMO, valid | {"card": 2}))

    def test_local_epoch_is_irrelevant(self):
        shifts = {"front": 0, "stock": -7, "card": 98}
        spec = DEMO | {
            "events": {
                name: [host, t + shifts[host]]
                for name, (host, t) in DEMO["events"].items()
            },
            "clocks": {
                host: [t - shifts[host] for t in interval]
                for host, interval in DEMO["clocks"].items()
            },
        }
        for a, b in zip(worlds(DEMO), worlds(spec), strict=True):
            self.assertEqual(a["arrivals"], b["arrivals"])
            self.assertEqual(a["last"], b["last"])
            self.assertEqual(readings(DEMO, a), readings(spec, b))
        before, after = analyze(DEMO), analyze(spec)
        for key in ("assignments", "cost", "chosen", "decode"):
            self.assertEqual(before[key], after[key])

    def test_tie(self):
        spec = DEMO | {"clocks": dict.fromkeys(DEMO["clocks"], [0, 0])}
        self.assertEqual(next(worlds(spec))["last"], ("card_sent", "stock_sent"))

    def test_known_travel_changes_order(self):
        join = DEMO["join"] | {"replies": {"stock_sent": 5, "card_sent": 3}}
        self.assertEqual(
            {w["last"] for w in worlds(DEMO | {"join": join})}, {("stock_sent",)}
        )

    def test_impossible_transit(self):
        self.assertEqual(
            list(worlds(DEMO | {"transit": [["reserve", "charge", 7, 8]]})), []
        )

    def test_budget_and_invalid_input(self):
        for extra in [{"stock": [0, 9000]}, {"stock": [0, True]}, {"front": [1, 1]}]:
            with self.assertRaises(ValueError):
                list(worlds(DEMO | {"clocks": DEMO["clocks"] | extra}))


class ProbeTests(unittest.TestCase):
    def test_drop_and_replay(self):
        r = analyze(DEMO)
        self.assertEqual(r["cost"], 3)
        self.assertEqual(r["chosen"], [p["name"] for p in DEMO["probes"][:2]])
        decoder = {row["values"]: row["last"] for row in r["decode"]}
        for w in worlds(DEMO):
            self.assertEqual(decoder[readings(DEMO, w)[:2]], w["last"])
        for drop in r["drop_tests"].values():
            a, b = drop["worlds"]
            self.assertNotEqual(a["last"], b["last"])
            self.assertEqual(len(drop["same_readings"]), 1)

    def test_impossibility(self):
        spec = DEMO | {"probes": DEMO["probes"][:1]}
        a, b = analyze(spec)["impossible"]["worlds"]
        self.assertNotEqual(a["last"], b["last"])
        self.assertEqual(readings(spec, a), readings(spec, b))

    def test_exhaustive_cost_oracle(self):
        from itertools import product

        for costs in product((1, 2, 4), repeat=3):
            probes = [
                p | {"cost": c} for p, c in zip(DEMO["probes"], costs, strict=True)
            ]
            # First two probes classify all three outcomes together. The
            # third reveals them alone. No other minimal covers are possible.
            r = analyze(DEMO | {"probes": probes})
            self.assertEqual(r["cost"], min(costs[0] + costs[1], costs[2]))
            self.assertEqual(len(r["chosen"]), 1 if costs[2] <= sum(costs[:2]) else 2)

    def test_no_probe_needed(self):
        r = analyze(DEMO | {"clocks": dict.fromkeys(DEMO["clocks"], [0, 0])})
        self.assertEqual((r["cost"], r["chosen"]), (0, []))

    def test_invalid_width(self):
        with self.assertRaises(ValueError):
            analyze(DEMO | {"probes": [DEMO["probes"][0] | {"width": 0}]})


class NecessaryBounds(unittest.TestCase):
    def test_equivalence_over_random_networks(self):
        from random import Random

        rng = Random(739)
        for _ in range(250):
            events = {k: [k, rng.randint(-5, 5)] for k in "abcd"}
            clocks = {k: [-2, 2] if k != "d" else [0, 0] for k in events}
            transit = [
                [
                    rng.choice("abcd"),
                    rng.choice("abcd"),
                    rng.randrange(4),
                    rng.randrange(4, 10),
                ]
                for _ in range(rng.randrange(6))
            ]
            join = {
                "replies": {"a": rng.randrange(3), "b": rng.randrange(3), "c": 0},
                "resume": "d",
                "wake_delay": [rng.randrange(2), 3],
            }
            case = {
                "events": events,
                "clocks": clocks,
                "transit": transit,
                "join": join,
            }
            self.assertEqual(list(worlds(case)), list(worlds(case, prune=False)))

    def test_upper_wake_bound_is_only_for_final_reply(self):
        case = DEMO | {
            "events": {"front": ["front", 100], "a": ["stock", 1], "b": ["card", 99]},
            "transit": [],
            "join": {
                "replies": {"a": 0, "b": 0},
                "resume": "front",
                "wake_delay": [1, 1],
            },
        }
        self.assertEqual(len(list(worlds(case))), 5)
