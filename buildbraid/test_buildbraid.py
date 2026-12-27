import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from buildbraid import Experiment

FIXTURE = Path(__file__).parent / "fixture"


class BuildTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "source"
        shutil.copytree(FIXTURE, self.root)
        self.recipe = self.root / "recipe.json"

    def test_search_and_replay(self):
        exp = Experiment(self.recipe)
        result = exp.search()
        self.assertEqual(exp.builds, 14)
        self.assertEqual(result["first_different_byte"], 21)
        self.assertEqual(
            [row["equals_clean"] for row in result["incremental"]], [True, False]
        )
        self.assertEqual(dict(result, reproduced=True), exp.replay(result))
        self.assertFalse((self.root / "item.html").exists())
        self.assertEqual((self.root / "price.txt").read_text(), "$4\n")

    def test_corrected_build(self):
        script = self.root / "render.py"
        script.write_text(
            script.read_text().replace("if not cache.exists()", "if True")
        )
        self.assertEqual(
            Experiment(self.recipe).search()["status"], "no_order_divergence"
        )

    def test_detect_instability(self):
        (self.root / "render.py").write_text(
            'from pathlib import Path\nPath("item.html").write_text(str(Path.cwd()))'
        )
        with self.assertRaisesRegex(ValueError, "unstable"):
            Experiment(self.recipe).search()

    def test_mutating_build(self):
        (self.root / "render.py").write_text(
            'from pathlib import Path\nPath("price.txt").write_text("0")'
        )
        with self.assertRaisesRegex(ValueError, "changed"):
            Experiment(self.recipe).search()

    def test_invalid_replay(self):
        with self.assertRaises(ValueError):
            Experiment(self.recipe).compare(["price.txt"], ["title.txt"])

    def test_paths(self):
        data = json.loads(self.recipe.read_text())
        data["artifact"] = "../price.txt"
        self.recipe.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            Experiment(self.recipe)

    def test_replay_detects_even_silent_drift_before_execution(self):
        original = json.loads(self.recipe.read_text())
        recorded = {"inputs_sha256": Experiment(self.recipe).input_digest}
        for delta in (
            {"command": original["command"] + ["--extra"]},
            {"artifact": "other.html"},
            {"edits": {**original["edits"], "price.txt": "$5"}},
        ):
            self.recipe.write_text(json.dumps({**original, **delta}))
            exp = Experiment(self.recipe)
            with self.assertRaisesRegex(ValueError, "recipe or sources"):
                exp.replay(recorded)
            self.assertEqual(exp.builds, 0)
        self.recipe.write_text(json.dumps(original, indent=4))
        self.assertEqual(
            Experiment(self.recipe).input_digest, recorded["inputs_sha256"]
        )
        with (self.root / "render.py").open("a") as f:
            f.write("\n# No observable change to the generated page\n")
        exp = Experiment(self.recipe)
        with self.assertRaisesRegex(ValueError, "recipe or sources"):
            exp.replay(recorded)
        self.assertEqual(exp.builds, 0)

    def test_reject_old_or_malformed_evidence(self):
        exp = Experiment(self.recipe)
        for report in ({}, {"inputs_sha256": exp.input_digest, "orders": ["ab", "ba"]}):
            with self.assertRaises(ValueError):
                exp.replay(report)
        self.assertEqual(exp.builds, 0)

    def test_reusable_starts(self):
        shared = Experiment(self.recipe)
        witness = shared.search(reuse_start=True)
        self.assertEqual(shared.builds, 12)
        self.assertEqual(Experiment(self.recipe).search(), witness)
        self.assertTrue(Experiment(self.recipe).replay(witness)["reproduced"])
        script = self.root / "render.py"
        script.write_text(
            script.read_text().replace("if not cache.exists()", "if True")
        )
        corrected = Experiment(self.recipe)
        self.assertEqual(
            corrected.search(reuse_start=True)["status"], "no_order_divergence"
        )
        self.assertEqual(corrected.builds, 10)

    def test_nonrelocatable_start(self):
        script = self.root / "render.py"
        script.write_text(
            'from pathlib import Path\nPath("item.html").write_text(str(Path.cwd()))'
        )
        with self.assertRaisesRegex(ValueError, "unstable baseline"):
            Experiment(self.recipe).search(reuse_start=True)
        script.write_text(
            'from pathlib import Path\nPath("item.html").write_text("ok")\nPath("other").symlink_to("item.html")'
        )
        with self.assertRaisesRegex(ValueError, "ordinary files"):
            Experiment(self.recipe).search(reuse_start=True)
