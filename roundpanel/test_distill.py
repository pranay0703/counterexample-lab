"""Check cardinality, every alternative, and ties without NumPy or SciPy."""

import unittest
from itertools import combinations
from random import Random

from field.distill import minimal_conflicts, minimum_rows


class MinimumPanels(unittest.TestCase):
    def test_superset_dominance_and_empty_masks(self):
        self.assertEqual(minimal_conflicts([0, 3, 3, 1, 2, 6, 7]), (1, 2))
        self.assertEqual(minimum_rows(minimal_conflicts([0, 0])), ((),))
        self.assertEqual(minimum_rows((3, 5, 6)), ((0, 1), (0, 2), (1, 2)))

    def test_all_minimum_subsets_against_direct_replay(self):
        rng = Random(367)
        for width in range(1, 10):
            for _ in range(40):
                masks = [rng.randrange(1 << width) for _ in range(rng.randrange(1, 30))]
                for size in range(width + 1):
                    expected = []
                    for choice in combinations(range(width), size):
                        rows = sum(1 << i for i in choice)
                        if all(not mask or mask & rows for mask in masks):
                            expected.append(choice)
                    if expected:
                        break
                self.assertEqual(
                    minimum_rows(minimal_conflicts(masks)), tuple(expected)
                )

    def test_last_year_does_not_wrap(self):
        self.assertEqual(minimum_rows((1 << 31, 3)), ((0, 31), (1, 31)))
