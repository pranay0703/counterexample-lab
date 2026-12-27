import itertools
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from mergegrid import fixture, frontier, frontier_bounds, git, islands, scan


class GridTests(unittest.TestCase):
    def test_all_small_frontiers(self):
        points = list(itertools.product(range(3), repeat=2))
        for mask in range(1 << len(points)):
            subset = {p for i, p in enumerate(points) if mask & (1 << i)}
            expected = sorted(
                p
                for p in subset
                if not any(q != p and q[0] <= p[0] and q[1] <= p[1] for q in subset)
            )
            self.assertEqual(frontier(subset), expected)
            self.assertEqual(
                [p for p in sorted(itertools.chain.from_iterable(islands(subset)))],
                sorted(subset),
            )

    def test_bounds_against_every_two_by_three_completion(self):
        points = list(itertools.product(range(2), range(3)))
        for statuses in itertools.product(("pass", "fail", "unknown"), repeat=6):
            cells = [statuses[:3], statuses[3:]]
            unresolved = [
                p for p, s in zip(points, statuses, strict=True) if s == "unknown"
            ]
            known = {p for p, s in zip(points, statuses, strict=True) if s == "fail"}
            outcomes = []
            for flags in itertools.product((False, True), repeat=len(unresolved)):
                failed = known | {
                    p for p, v in zip(unresolved, flags, strict=True) if v
                }
                outcomes.append(set(frontier(failed)))
            bounds = frontier_bounds(cells)
            self.assertEqual(bounds["guaranteed"], sorted(set.intersection(*outcomes)))
            self.assertEqual(bounds["possible"], sorted(set.union(*outcomes)))

    def test_frontier_uncertainty_is_directional(self):
        cells = [["blocked", "fail", "unknown"], ["conflict", "pass", "fail"]]
        self.assertEqual(
            frontier_bounds(cells),
            {"guaranteed": [], "possible": [(0, 0), (0, 1), (1, 0)]},
        )
        cells[0][0] = "pass"
        self.assertEqual(frontier_bounds(cells)["guaranteed"], [(0, 1)])

    def test_dirty_checkout_and_green_tips(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)
            fixture(repo)
            (repo / "a").write_text("dirty")

            def snapshot():
                return (
                    git(repo, "status", "--porcelain"),
                    git(repo, "count-objects", "-v"),
                    git(repo, "show-ref"),
                    (repo / "a").read_text(),
                )

            before = snapshot()
            command = [sys.executable, "check.py"]
            result = scan(repo, "aside", "bside", command)
            self.assertEqual(result["observed_frontier"], [(0, 2), (2, 0)])
            self.assertEqual(result["islands"], [[(0, 2)], [(2, 0)], [(2, 2)]])
            self.assertEqual(result["cells"][-1][-1], "pass")
            for bound in result["frontier_bounds"].values():
                self.assertEqual(bound, result["observed_frontier"])
            replay = scan(
                repo, result["rows"][0], result["columns"][2], command, pair=True
            )
            self.assertEqual(replay["cells"], [["fail"]])
            self.assertEqual(snapshot(), before)

    def test_unknown_and_blocked(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)
            fixture(repo)
            for expression, expected in [("a and b", "unknown"), ("a", "blocked")]:
                code = (
                    "from pathlib import Path; a,b=[int(Path(x).read_text()) for x in 'ab']; raise SystemExit(2 if "
                    + expression
                    + " else 0)"
                )
                result = scan(
                    repo, "aside", "bside", [sys.executable, "-c", code], pair=True
                )
                self.assertEqual(result["cells"], [[expected]])
                self.assertFalse(result["observed_frontier"])

    def test_text_conflict_is_not_semantic_failure(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)
            fixture(repo)
            (repo / "a").write_text("incompatible")
            git(
                repo,
                "-c",
                "user.name=Demo",
                "-c",
                "user.email=demo@example.invalid",
                "commit",
                "-qam",
                "conflict",
            )
            result = scan(
                repo, "aside", "bside", [sys.executable, "check.py"], pair=True
            )
            self.assertEqual(result["cells"], [["conflict"]])
            self.assertFalse(result["islands"])
