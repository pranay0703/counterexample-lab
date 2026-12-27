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


class RoutingPolicyTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(DEMO.read_text())

    def test_both_directions_must_be_blocked(self):
        from rollword import handoffs

        plan = handoffs(self.spec)
        self.assertEqual(plan["runs"], 28)
        self.assertEqual(plan["single_bans"], [])
        self.assertEqual(plan["failing_prefixes"], 6)
        self.assertEqual(len(plan["evidence"]), 2)
        for witness in plan["evidence"]:
            self.assertEqual(replay(self.spec, witness)["status"], "reproduced")

    def test_asymmetric_stale_observation(self):
        from rollword import handoffs

        self.spec["operations"]["credit"]["new"] = [
            "UPDATE wallet SET shadow=shadow+1,legacy=legacy+1",
            "INSERT INTO receipts VALUES(1)",
        ]
        self.spec["observe"] = "SELECT shadow=0 OR shadow=:step AS ok FROM wallet"
        plan = handoffs(self.spec, depth=2)
        self.assertEqual(len(plan["single_bans"]), 0)
        # Check an explicit direction through a separate route log.
        self.spec["schema"] += " CREATE TABLE log(c TEXT);"
        for mode, sql in self.spec["operations"]["credit"].items():
            sql.append(f"INSERT INTO log VALUES('{mode}')")
        self.spec["observe"] = (
            "SELECT NOT EXISTS (SELECT 1 FROM log a JOIN log b ON a.rowid+1=b.rowid WHERE a.c='old' AND b.c='new') AS ok"
        )
        result = handoffs(self.spec)
        self.assertEqual(result["single_bans"], [["credit", "old", "credit", "new"]])
        self.assertEqual(len(result["evidence"]), 1)
        self.assertEqual(
            replay(self.spec, result["evidence"][0])["status"], "reproduced"
        )

    def test_incomplete_never_certifies_a_policy(self):
        from rollword import handoffs

        for limit in [1, 3, 27]:
            report = handoffs(self.spec, budget=limit)
            self.assertEqual(report["status"], "incomplete")
            self.assertNotIn("single_bans", report)
        self.spec["observe"] = "SELECT 0 AS ok"
        self.assertEqual(handoffs(self.spec)["eligible_words"], 0)

    def test_fork_preserves_commits_and_run_accounting(self):
        from rollword import handoffs

        for limit in (1, 2, 3, 4, 12, 28, 5000):
            self.assertEqual(
                handoffs(self.spec, budget=limit),
                handoffs(self.spec, budget=limit, fork=True),
            )

    def test_refuse_uncommitted_or_temporary_schema(self):
        from rollword import handoffs

        for suffix in (
            "BEGIN;",
            "CREATE TEMP TABLE foo(x);",
            "PRAGMA foreign_keys=OFF;",
        ):
            with self.assertRaisesRegex(ValueError, "fork requires"):
                handoffs(
                    self.spec | {"schema": self.spec["schema"] + suffix}, fork=True
                )
