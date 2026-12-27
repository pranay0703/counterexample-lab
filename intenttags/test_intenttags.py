import random
import unittest
from copy import deepcopy
from itertools import combinations, product

from intenttags import DEMO, solve, verify


def brute_force(spec):
    n, m = len(spec["left"]), len(spec["right"])
    for count in range(1, max(n, m) + 1):
        for tags in product(range(count), repeat=n + m):
            cells = {}
            for i, j in product(range(n), range(m)):
                key = (
                    spec["left"][i]["visible"],
                    tags[i],
                    spec["right"][j]["visible"],
                    tags[n + j],
                )
                choices = set(spec["allowed"][i][j])
                cells[key] = cells.get(key, choices) & choices
            if all(cells.values()):
                return count
    raise AssertionError


class CompilerTests(unittest.TestCase):
    def test_pairwise_intersection_fails(self):
        options = [set(c) for row in DEMO["allowed"] for c in row]
        self.assertTrue(all(a & b for a, b in combinations(options, 2)))
        report = solve(DEMO)
        self.assertEqual(report["alphabet"], 3)
        self.assertEqual(report["lower_bound"]["assignments"], 16)
        self.assertTrue(verify(DEMO, report))

    def test_observable_states_are_free(self):
        spec = deepcopy(DEMO)
        for side in ["left", "right"]:
            for h in spec[side]:
                h["visible"] = h["id"]
        report = solve(spec)
        self.assertEqual(report["alphabet"], 1)
        self.assertIsNone(report["lower_bound"])
        self.assertTrue(verify(spec, report))

    def test_bad_proofs(self):
        for corrupt in ("decoder", "coverage", "indices", "mergable"):
            report = solve(DEMO)
            if corrupt == "decoder":
                report["merge"][0]["outcome"] = "Ada"
            elif corrupt == "coverage":
                report["lower_bound"]["rectangles"] = []
            elif corrupt == "indices":
                report["lower_bound"]["rectangles"] = [[[-1], [0]]]
            else:
                report["lower_bound"]["rectangles"] = [[[0], [0]]]
            with self.subTest(corrupt=corrupt), self.assertRaises(ValueError):
                verify(DEMO, report)

    def test_certificate_requires_integer_tags_and_counts(self):
        for field, value in [
            ("left", False),
            ("right", 0.0),
            ("alphabet", 2.0),
            ("assignments", 16.0),
        ]:
            report = solve(DEMO)
            if field in ("left", "right"):
                report["merge"][0][field][1] = value
            else:
                report["lower_bound"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(DEMO, report)

    def test_compare_raw_tag_search(self):
        rng = random.Random(421)
        for _ in range(40):
            spec = {
                side: [
                    {"id": str(i), "visible": rng.choice("xy")}
                    for i in range(rng.randint(1, 3))
                ]
                for side in ("left", "right")
            }
            spec["allowed"] = [
                [rng.sample("abc", rng.randint(1, 3)) for _ in spec["right"]]
                for _ in spec["left"]
            ]
            report = solve(spec)
            self.assertEqual(report["alphabet"], brute_force(spec))
            self.assertTrue(verify(spec, report))

    def test_reject_bad_input(self):
        for cell in (None, [], [""], "x"):
            spec = deepcopy(DEMO)
            spec["allowed"][0][0] = cell
            with self.subTest(cell=cell), self.assertRaises(ValueError):
                solve(spec)


if __name__ == "__main__":
    unittest.main()
