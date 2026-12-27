import json
import unittest
from pathlib import Path

from timetable import Timetable


def demo():
    return json.loads(Path(__file__).with_name("departure.json").read_text())


class Tests(unittest.TestCase):
    def test_arrivals_hidden_until_observed(self):
        table = Timetable(demo())
        self.assertEqual(len(list(table.split(table.worlds, "Arcade", 0))), 1)
        self.assertEqual(len(list(table.split(table.worlds, "Arcade", 5))), 2)
        groups = table.advance(tuple(table.worlds), "Arcade", 0, "bus")
        self.assertEqual([row[1] for row in groups], [10, 22])

    def test_board_changes_information(self):
        data = demo()
        data["worlds"]["west-road"]["trips"].pop(0)
        table = Timetable(data)
        self.assertEqual(len(list(table.split(table.worlds, "Arcade", 0))), 2)

    def test_transfer_and_unreachable(self):
        data = demo()
        data["worlds"] = {
            "change": {
                "trips": [
                    ["slow", "Arcade", "X", 0, 6],
                    ["fast", "Arcade", "X", 1, 4],
                    ["transfer", "X", "Terminal", 4, 7],
                ]
            },
            "closed": {"trips": []},
        }
        table = Timetable(data)
        self.assertEqual(
            table.clairvoyant("change"), {"arrival": 7, "rides": ["fast", "transfer"]}
        )
        self.assertIsNone(table.clairvoyant("closed"))

    def test_invalid_trips(self):
        for row in (
            ["bus", "a", "b", 9, 10],
            ["a", "c", "d", 6, 6],
            ["a", "c", "d", True, 5],
        ):
            data = demo()
            data["worlds"]["west-road"]["trips"].append(row)
            with self.assertRaises(ValueError):
                Timetable(data)
