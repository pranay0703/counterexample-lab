import json
import random
import unittest
from itertools import product
from pathlib import Path

from sumfork import analyze, distinguish, resolve

HERE = Path(__file__).parent


class SumTests(unittest.TestCase):
    def setUp(self):
        self.data = (HERE / "demo.csv").read_bytes()
        self.spec = json.loads((HERE / "demo.json").read_text())

    def test_four_totals(self):
        report = analyze(self.data, self.spec)
        self.assertEqual(
            [w["sum"] for w in report["worlds"]],
            ["3750", "3.75", "4750", "4.75", "3750"],
        )
        self.assertEqual(
            report["plan"],
            {"status": "ask", "cost": 3, "chosen": [1, 3], "different_sum_pairs": 9},
        )

    def test_impossible_pair(self):
        self.spec["questions"] = self.spec["questions"][:1]
        report = analyze(self.data, self.spec)
        a, b = [report["worlds"][i] for i in report["plan"]["witness"]]
        self.assertEqual(a["answers"], b["answers"])
        self.assertNotEqual(a["sum"], b["sum"])

    def test_parse_difference_can_cancel(self):
        report = analyze(
            b"1,000\r\n-1,000\r\n",
            {"pipelines": [{}, {"decimal": ","}], "questions": []},
        )
        self.assertEqual(report["plan"]["status"], "determined")
        self.assertEqual(report["plan"]["cost"], 0)

    def test_unicode_and_multiline(self):
        data = '"a\nb";１２.３０\r\nc;1.1'.encode()
        report = analyze(
            data,
            {
                "pipelines": [{"column": 1}, {"column": 1, "normalize": "NFKC"}],
                "questions": [{"record": 2, "cost": 1}],
            },
        )
        self.assertEqual(report["rejected"][0]["id"], 0)
        self.assertEqual(
            report["worlds"], [{"id": 1, "sum": "13.4", "answers": ["1.1"]}]
        )

    def test_bom_required_for_utf16(self):
        spec = {"pipelines": [{"encoding": "utf-16"}], "questions": []}
        with self.assertRaisesRegex(ValueError, "byte order mark"):
            analyze("12".encode("utf-16-le"), spec)
        for order in ("utf-16-le", "utf-16-be"):
            self.assertEqual(
                analyze("\ufeff12".encode(order), spec)["worlds"][0]["sum"], "12"
            )

    def test_fixed_precision(self):
        value = "9" * 64
        data = (value + "\n0." + "0" * 61 + "1").encode()
        report = analyze(data, {"pipelines": [{}], "questions": []})
        self.assertEqual(report["worlds"][0]["sum"], value + "." + "0" * 61 + "1")

    def test_malformed_grouping(self):
        with self.assertRaisesRegex(ValueError, "no valid"):
            analyze(b"1,23,345", {"pipelines": [{}], "questions": []})

    def test_against_grouping_oracle(self):
        rng = random.Random(301)
        for _ in range(100):
            qs = [{"cost": rng.randrange(1, 6)} for _ in range(5)]
            worlds = [
                {
                    "id": i,
                    "sum": rng.randrange(3),
                    "answers": [rng.randrange(3) for _ in qs],
                }
                for i in range(7)
            ]
            options = []
            for flags in product([False, True], repeat=len(qs)):
                ids = [j for j, flag in enumerate(flags) if flag]
                groups = {}
                for w in worlds:
                    signature = tuple(w["answers"][j] for j in ids)
                    groups.setdefault(signature, set()).add(w["sum"])
                if all(len(g) == 1 for g in groups.values()):
                    options.append((sum(qs[j]["cost"] for j in ids), len(ids), ids))
            plan = distinguish(worlds, qs)
            if options:
                self.assertEqual(
                    (plan["cost"], len(plan["chosen"]), plan["chosen"]), min(options)
                )
            else:
                self.assertEqual(plan["status"], "unresolved")

    def test_all_answer_classes(self):
        report = analyze(self.data, self.spec)
        for world in report["worlds"]:
            answers = [world["answers"][j] for j in report["plan"]["chosen"]]
            decision = resolve(report, answers)
            self.assertEqual(world["sum"], decision["sum"])
            self.assertIn(world["id"], decision["pipelines"])
        self.assertEqual(
            resolve(report, [True, "1250"]), {"sum": "3750", "pipelines": [0, 4]}
        )
        for invalid in [[0, "1250"], [True, 1250], [True], [True, "1251"], None, {}]:
            with self.assertRaises(ValueError):
                resolve(report, invalid)

    def test_no_questions(self):
        self.spec["questions"] = []
        with self.assertRaisesRegex(ValueError, "no sufficient"):
            resolve(analyze(self.data, self.spec), [])
        self.spec["pipelines"] = [{}]
        self.assertEqual(
            resolve(analyze(self.data, self.spec), []),
            {"sum": "4750", "pipelines": [0]},
        )


class PairCover(unittest.TestCase):
    def test_subsumed_conflicts_retain_all_pairs(self):
        worlds = [
            {"sum": i, "answers": answers, "id": i}
            for i, answers in enumerate(
                [[0, 0, 0, 0], [0, 1, 1, 0], [1, 1, 1, 1], [1, 0, 0, 1]]
            )
        ]
        result = distinguish(worlds, [{"cost": 1}] * 4)
        self.assertEqual(
            result,
            {"status": "ask", "cost": 2, "chosen": [0, 1], "different_sum_pairs": 6},
        )

    def test_sixteen_forced_questions(self):
        worlds = [
            {"sum": str(i), "id": i, "answers": [i == q for q in range(16)]}
            for i in range(17)
        ]
        result = distinguish(worlds, [{"cost": i + 1} for i in range(16)])
        self.assertEqual(result["chosen"], list(range(16)))
        self.assertEqual(result["cost"], 136)

    def test_different_totals_without_questions(self):
        worlds = [
            {"sum": v, "id": i, "answers": []} for i, v in enumerate(("a", "b", "c"))
        ]
        self.assertEqual(
            distinguish(worlds, []), {"status": "unresolved", "witness": [1, 2]}
        )
