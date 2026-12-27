import unittest
from itertools import permutations

from order_statistics import oracle, scenarios


class OrderStatistics(unittest.TestCase):
    def test_direct_event_replay(self):
        spec = {
            "ends": [3, 9],
            "producers": {
                "a": [["a0", "mark", 2], ["a1", "mark", 4], ["a2", "data", 1, 1]],
                "b": [["b0", "mark", 3], ["b1", "data", 2, 1]],
                "c": [["c0", "mark", 6], ["c1", "data", 7, 1]],
            },
        }
        streams = spec["producers"]
        counts = {"a2": 0, "b1": 0, "c1": 0}
        schedules = set(permutations("aaabbcc"))
        for order in schedules:
            cursor = dict.fromkeys(streams, 0)
            marks = dict.fromkeys(streams, 0)
            for source in order:
                name, kind, time, *_ = streams[source][cursor[source]]
                cursor[source] += 1
                if kind == "mark":
                    marks[source] = time
                elif min(marks.values()) >= next(e for e in spec["ends"] if time < e):
                    counts[name] += 1
        self.assertEqual(oracle(spec), (len(schedules), counts))

    def test_catalog_coverage(self):
        counts = positive = large = index = 0
        for spec in scenarios():
            index += 1
            orders, result = oracle(spec)
            counts += len(result)
            positive += sum(bool(v) for v in result.values())
            large += orders > 2**64 - 1
        self.assertEqual((index, counts, positive, large), (116, 1696, 290, 8))
