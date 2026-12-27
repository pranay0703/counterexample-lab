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

    def test_no_extra_or_repeated_policy_entries(self):
        for item in (
            "extra_history",
            "extra_side",
            "duplicate_axis",
            "duplicate_rectangle",
        ):
            report = solve(DEMO)
            rectangles = report["lower_bound"]["rectangles"]
            if item == "extra_history":
                report["encoders"]["left"]["undeclared"] = 0
            elif item == "extra_side":
                report["encoders"]["third"] = {}
            elif item == "duplicate_axis":
                rectangles[0][0].append(rectangles[0][0][0])
            else:
                rectangles.append(rectangles[0])
            with self.subTest(item=item), self.assertRaises(ValueError):
                verify(DEMO, report)

    def test_larger_conflicts_are_subsumed(self):
        from intenttags import remove_supersets

        conflicts = {
            ((0, 1), (1,)),
            ((0, 1, 2), (0, 1)),
            ((0, 2), (1, 2)),
            ((0, 1), (0, 1)),
        }
        self.assertEqual(
            list(remove_supersets(conflicts)), [[[0, 1], [1]], [[0, 2], [1, 2]]]
        )
        report = solve(DEMO)
        self.assertTrue(verify(DEMO, report))
        for (a, b), (c, d) in combinations(report["lower_bound"]["rectangles"], 2):
            self.assertFalse(set(a) <= set(c) and set(b) <= set(d))
            self.assertFalse(set(c) <= set(a) and set(d) <= set(b))

    def test_fast_path_and_fallback_against_full_partitions(self):
        from intenttags import encoders, partition_count

        rng = random.Random(735)
        for _ in range(100):
            spec = {
                side: [
                    {"visible": rng.choice("xy"), "id": str(i)}
                    for i in range(rng.randint(1, 5))
                ]
                for side in ("left", "right")
            }
            spec["allowed"] = [
                [rng.sample("abcd", rng.randint(1, 4)) for _ in spec["right"]]
                for _ in spec["left"]
            ]
            for size in range(1, 6):
                views = tuple(row["visible"] for row in spec["left"])
                self.assertEqual(
                    partition_count(views, size), len(list(encoders(views, size)))
                )
            fast = solve(spec)
            self.assertTrue(verify(spec, fast))
            self.assertEqual(fast["alphabet"], solve(spec, direct=False)["alphabet"])


if __name__ == "__main__":
    unittest.main()
