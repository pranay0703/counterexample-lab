import unittest
from itertools import combinations_with_replacement, product

from adjacent import timer_cost


def expanded(a, b, latest):
    pairs = [
        (x, y)
        for x in range(a[0], a[1] + 1)
        for y in range(b[0], b[1] + 1)
        if min(x, y) <= latest
    ]
    if not pairs:
        return 0, None
    prices = []
    for u, v in product([0, 1, 2], repeat=2):
        seen = {}
        for x, y in pairs:
            key = (x // u if u else None, y // v if v else None)
            result = (x <= y, y <= x)
            if seen.setdefault(key, result) != result:
                break
        else:
            prices.append({0: 0, 1: 2, 2: 1}[u] + {0: 0, 1: 2, 2: 1}[v])
    return len(pairs), min(prices)


class Adjacency(unittest.TestCase):
    def test_exhaustive_small_intervals(self):
        intervals = list(combinations_with_replacement(range(6), 2))
        for a, b, limit in product(intervals, intervals, range(6)):
            self.assertEqual(timer_cost(a, b, limit), expanded(a, b, limit))

    def test_large_integer_domain(self):
        self.assertEqual(timer_cost((0, 10**12), (0, 10**12), 0), (2 * 10**12 + 1, 4))
        self.assertEqual(timer_cost((1, 2), (1, 1), 1), (2, 1))
        with self.assertRaises(ValueError):
            timer_cost((False, 1), (0, 1), 0)
