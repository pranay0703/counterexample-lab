import json
import unittest
from pathlib import Path

from join_timing import outcomes, reconstruct, worlds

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
