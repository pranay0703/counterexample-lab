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
        self.assertEqual(result, exp.compare(*result["orders"]))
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
