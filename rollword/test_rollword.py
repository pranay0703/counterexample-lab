import json
import sqlite3
import unittest

from rollword import DEMO, replay, search


class RollingTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(DEMO.read_text())

    def test_controls_replay_and_tamper(self):
        result = search(self.spec)
        self.assertEqual(result["word"], ["credit", "credit"])
        self.assertEqual(result["route"], ["old", "new"])
        self.assertEqual(replay(self.spec, result)["status"], "reproduced")
        result["traces"]["old"][0]["observed"]["legacy"] = 5
        with self.assertRaises(ValueError):
            replay(self.spec, result)

    def test_control_failure_even_when_it_recovers(self):
        self.spec["observe"] = "SELECT :step>1 AS ok"
        result = search(self.spec, depth=3)
        self.assertEqual(
            result, {"status": "bounded_clean", "runs": 2, "completed_depth": 3}
        )

    def test_replay_distinguishes_booleans_from_integers(self):
        result = search(self.spec)
        result["traces"]["old"][0]["observed"]["ok"] = True
        with self.assertRaises(ValueError):
            replay(self.spec, result)

    def test_shortest_depth_three(self):
        self.spec["observe"] = (
            "SELECT :step<3 OR max(legacy,shadow)=:step AS ok FROM wallet"
        )
        self.assertEqual(search(self.spec, 2)["status"], "bounded_clean")
        witness = search(self.spec, 3)
        self.assertEqual(witness["route"], ["old", "old", "new"])
        self.assertEqual(replay(self.spec, witness)["status"], "reproduced")

    def test_repaired_dual_write(self):
        self.spec["operations"]["credit"]["new"][0] = (
            "UPDATE wallet SET legacy=legacy+1, shadow=legacy+1"
        )
        self.assertEqual(
            search(self.spec, 4),
            {"status": "bounded_clean", "runs": 28, "completed_depth": 4},
        )

    def test_budget_never_means_clean(self):
        self.assertEqual(search(self.spec, budget=2)["status"], "incomplete")

    def test_sql_error_is_not_a_witness(self):
        self.spec["operations"]["credit"]["new"].append("SELECT * FROM bad")
        with self.assertRaises(sqlite3.Error):
            search(self.spec)

    def test_bad_observer(self):
        for query in (
            "SELECT 1",
            "SELECT NULL AS ok",
            "SELECT 1 AS ok UNION ALL SELECT 1",
        ):
            self.spec["observe"] = query
            with self.assertRaises(ValueError):
                search(self.spec)
