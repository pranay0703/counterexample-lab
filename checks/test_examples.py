"""Exercise published commands from outside the checkout, including JSON replay."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


class PublicExamples(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="lab examples ")
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)

    def invoke(self, script, *args):
        output = subprocess.check_output(
            [sys.executable, ROOT / script, *args], cwd=self.cwd, timeout=60
        )
        return json.loads(output)

    def report(self, name):
        result = self.invoke("lab.py", "demo", name, "--json")
        path = self.cwd / f"{name} report.json"
        path.write_text(json.dumps(result[name]["report"]))
        return path

    def test_catalog(self):
        entries = self.invoke("lab.py", "list", "--json")
        folders = {
            p.parent.name for p in ROOT.glob("*/*.py") if p.stem == p.parent.name
        }
        self.assertEqual(folders, set(entries))
        for name, entry in entries.items():
            self.assertIn(
                f"[{entry['title']}]({name}/)", (ROOT / "README.md").read_text()
            )
        for track in {value["track"] for value in entries.values()}:
            self.assertEqual(
                self.invoke("lab.py", "list", track, "--json"),
                {k: v for k, v in entries.items() if v["track"] == track},
            )

    def test_backport_matrix(self):
        scan = self.report("mergegrid")
        plan = self.invoke("mergegrid/deferrals.py", scan)
        path = self.cwd / "withdrawals.json"
        path.write_text(json.dumps(plan))
        result = self.invoke("mergegrid/deferrals.py", scan, "--verify", path)
        self.assertEqual(
            result, {"verified": True, "covered_pairs": 3, "minimum_cost": 2}
        )

    def test_query_fixture(self):
        result = self.invoke(
            "query_rehearsal/query_rehearsal.py",
            "--replay",
            self.report("query_rehearsal"),
        )
        self.assertEqual(result["status"], "reproduced")

    def test_mixed_rollout(self):
        result = self.invoke(
            "rollword/rollword.py",
            "replay",
            ROOT / "rollword/demo.json",
            self.report("rollword"),
        )
        self.assertEqual(result["status"], "reproduced")

    def test_decoder(self):
        result = self.invoke(
            "intenttags/intenttags.py", "demo", "--verify", self.report("intenttags")
        )
        self.assertTrue(result["verified"])

    def test_build_orders(self):
        result = self.invoke(
            "buildbraid/buildbraid.py", "demo", "--replay", self.report("buildbraid")
        )
        self.assertTrue(result["reproduced"])

    def test_journey(self):
        path = self.report("connections")
        result = self.invoke("connections/connections.py", "demo", "--replay", path)
        self.assertEqual(result, json.loads(path.read_text())["replay"])

    def test_repair_branch(self):
        result = self.invoke(
            "roundpanel/roundpanel.py",
            ROOT / "roundpanel/contradiction.json",
            "--repair",
        )
        self.assertEqual(result["audit_probe"]["worst_repairs"], 2)
        self.assertEqual(result["audit_probe"]["worst_trees"], 7)
