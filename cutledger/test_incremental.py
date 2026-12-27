import unittest
from random import Random

from cutledger import analyze, verify


class DirtyTables(unittest.TestCase):
    def test_repeated_mixed_case_writes_and_read_dependencies(self):
        tables = {
            name: {"columns": ["v"], "initial": [[1]], "copied": [[3]]}
            for name in ["Source", "Sink"]
        }
        spec = {
            "tables": tables,
            "transactions": [
                ["UPDATE source SET v=v+1"],
                ["UPDATE source SET v=v+1"],
                ["INSERT INTO SINK SELECT v FROM source", "DELETE FROM sink WHERE v=1"],
                ["DELETE FROM source"],
            ],
        }
        plan = analyze(spec)
        self.assertEqual(plan["possible_cuts"], [3])
        self.assertEqual(plan, analyze(spec, incremental=False))
        self.assertEqual(verify(spec, plan)["status"], "verified")

    def test_sparse_changes_keep_snapshot_at_earlier_optimum(self):
        rng = Random(507)
        for _ in range(30):
            names = [f"t{i}" for i in range(6)]
            tables = {
                t: {
                    "columns": ["value"],
                    "initial": [[0]],
                    "copied": [[rng.randrange(3)]],
                    "cost": rng.randrange(1, 10),
                }
                for t in names
            }
            tx = [
                [
                    f"UPDATE {rng.choice(names)} SET value=value+1"
                    for _ in range(rng.randint(1, 3))
                ]
                for _ in range(18)
            ]
            spec = {"tables": tables, "transactions": tx}
            self.assertEqual(analyze(spec), analyze(spec, incremental=False))

    def test_unchanged_rows_still_consume_budget(self):
        table = {"columns": ["payload"], "initial": [["z" * 25000]], "copied": []}
        spec = {
            "tables": {
                "large": table,
                "tiny": {"columns": ["v"], "initial": [], "copied": []},
            },
            "transactions": [["DELETE FROM tiny"]] * 81,
        }
        for mode in (True, False):
            with self.assertRaisesRegex(ValueError, "budget"):
                analyze(spec, incremental=mode)
