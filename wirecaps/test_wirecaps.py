import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from wirecaps import DEMO, encode, solve


class Tests(unittest.TestCase):
    def test_reordering(self):
        out = solve(DEMO)
        self.assertEqual(out["candidates"], 5)
        self.assertEqual(out["solution"]["order"], (0, 1))
        self.assertEqual(out["solution"]["sizes"], [6, 8])
        self.assertEqual(
            len(encode(b"customer_name14", b"customer_namecustomer_id")), 7
        )

    def test_conflict(self):
        data = deepcopy(DEMO)
        data["files"][1]["cap"] = 7
        r = solve(data)
        self.assertEqual(r["minimum_conflict"], (0, 1))
        self.assertEqual([r["relax_one"][i]["sizes"][i] for i in range(2)], [7, 8])

    def test_empty_best(self):
        with TemporaryDirectory() as d:
            Path(d, "packet").write_bytes(bytes(range(256)))
            out = solve(
                {"atoms": ["ab"], "files": [{"path": "packet", "cap": 300}]}, Path(d)
            )
            self.assertEqual(out["dictionary_hex"], "")

    def test_two_unattainable(self):
        r = solve({"atoms": [], "files": [{"text": "", "cap": 0}] * 2})
        self.assertEqual(r["minimum_conflict"], (0,))
        self.assertEqual(r["relax_one"], {0: None, 1: None})

    def test_bounds(self):
        with self.assertRaises(ValueError):
            solve({"atoms": ["ab"] * 7, "files": []})

    def test_simultaneous_repair(self):
        spec = deepcopy(DEMO)
        for f in spec["files"]:
            f["cap"] = 1
        out = solve(spec)
        self.assertEqual(out["relax_one"], {0: None, 1: None})
        plan = out["minimum_extra_bytes"]
        self.assertEqual(plan["increase"], [6, 6])
        self.assertEqual(plan["total"], 12)
        self.assertEqual(plan["order"], (1, 0))
        dictionary = bytes.fromhex(plan["dictionary_hex"])
        for f, delta in zip(spec["files"], plan["increase"], strict=True):
            self.assertEqual(
                len(encode(f["text"].encode(), dictionary)), f["cap"] + delta
            )

    def test_joint_minimum_against_all_smaller_budget_allocations(self):
        # Search cap assignments directly, independently of shortfall ranking.
        from itertools import product

        for caps in product(range(4, 7), repeat=2):
            spec = deepcopy(DEMO)
            for f, cap in zip(spec["files"], caps, strict=True):
                f["cap"] = cap
            plan = solve(spec)["minimum_extra_bytes"]
            self.assertEqual(plan["total"], sum(plan["increase"]))
            for total in range(plan["total"] + 1):
                for i in range(total + 1):
                    spec["files"][0]["cap"] = caps[0] + i
                    spec["files"][1]["cap"] = caps[1] + total - i
                    if "solution" in solve(spec):
                        self.assertEqual(plan["total"], total)
                        self.assertLessEqual(max(plan["increase"]), max(i, total - i))

    def test_size_order_and_tie_break_against_exhaustive(self):
        from itertools import permutations
        from random import Random

        rng = Random(723)
        atoms = ["device", "day", "station", "5", "xyz-"]
        files = ["device=5", "day=5", "station=xyz-"]
        grammar = []
        for size in range(6):
            for order in permutations(range(5), size):
                dictionary = "".join(atoms[i] for i in order).encode()
                costs = [len(encode(text.encode(), dictionary)) for text in files]
                grammar.append((len(dictionary), sum(costs), order, costs))
        for _ in range(20):
            caps = [rng.randint(4, 14) for _ in files]
            result = solve(
                {
                    "atoms": atoms,
                    "files": [
                        {"text": f, "cap": n} for f, n in zip(files, caps, strict=True)
                    ],
                }
            )
            valid = [
                r
                for r in grammar
                if all(x <= y for x, y in zip(r[3], caps, strict=True))
            ]
            self.assertEqual(result["candidates"], len(grammar))
            if valid:
                size, _, order, costs = min(valid)
                self.assertEqual(result["solution"]["order"], order)
                self.assertEqual(result["solution"]["sizes"], costs)
                self.assertEqual(result["measured"], sum(r[0] <= size for r in grammar))
            else:
                self.assertEqual(result["measured"], len(grammar))
                self.assertNotIn("solution", result)

    def test_objectives_with_and_without_concessions(self):
        from itertools import permutations

        atoms = ["longitude", "latitude", "timestamp"]
        texts = ["longitude:43", "latitude:56", "timestamp:1"]
        candidates = []
        for n in range(4):
            for order in permutations(range(3), n):
                dictionary = "".join(atoms[i] for i in order).encode()
                sizes = [len(encode(text.encode(), dictionary)) for text in texts]
                candidates.append((order, len(dictionary), sizes))
        for cap in (1, 8, 20):
            spec = {"atoms": atoms, "files": [{"text": s, "cap": cap} for s in texts]}
            for goal in ("dictionary", "payload", "total"):

                def cost(candidate, cap=cap, goal=goal):
                    order, size, sizes = candidate
                    excess = [max(n - cap, 0) for n in sizes]
                    wire = sum(sizes)
                    preference = {
                        "dictionary": (size, wire),
                        "payload": (wire, size),
                        "total": (size + wire, size),
                    }[goal]
                    return (
                        sum(excess),
                        max(excess),
                        sum(n > 0 for n in excess),
                        preference,
                        order,
                    )

                result = solve(spec, objective=goal)
                chosen = result.get("solution") or result["minimum_extra_bytes"]
                self.assertEqual(chosen["order"], min(candidates, key=cost)[0])
        with self.assertRaises(ValueError):
            solve(spec, objective="average")

    def test_shared_prioritizes_fewer_misses_over_smaller_excess(self):
        spec = {
            "atoms": ["longitude", "latitude", "timestamp"],
            "files": [
                {"text": "longitude:43", "cap": 4},
                {"text": "latitude:56", "cap": 7},
                {"text": "timestamp:1", "cap": 6},
            ],
        }
        repair = solve(spec, objective="total")["minimum_extra_bytes"]
        self.assertEqual(repair["total"], 3)
        self.assertEqual(sum(n > 0 for n in repair["increase"]), 2)
        plan = solve(spec, objective="shared")["plan"]
        self.assertEqual((plan["misses"], plan["excess"]), (1, 4))
        self.assertEqual(plan["order"], (0, 1, 2))

    def test_shared_bounds_and_replay(self):
        spec = {"atoms": ["a", "b"], "files": [{"text": "", "cap": 2}] * 256}
        out = solve(spec, objective="shared")
        self.assertEqual(out["candidates"], 5)
        self.assertLess(out["streams"], 5 * 256)
        self.assertEqual(out["plan"]["order"], ())
        self.assertEqual(out["plan"]["sizes"], [2] * 256)
        self.assertEqual(out["plan"]["total"], 512)
        with self.assertRaises(ValueError):
            solve(spec)
        spec["files"].append({"text": "", "cap": 0})
        with self.assertRaises(ValueError):
            solve(spec, objective="shared")

    def test_shared_bound_against_full_enumeration(self):
        from itertools import permutations
        from random import Random

        rng = Random(931)
        atoms = ["aa", "a", "b", "雪"]
        texts = [rng.choice(atoms) * rng.randrange(20) for _ in range(17)]
        rows = []
        for k in range(5):
            for order in permutations(range(4), k):
                d = "".join(atoms[i] for i in order).encode()
                sizes = [len(encode(x.encode(), d)) for x in texts]
                rows.append((order, sizes, len(d)))
        for _ in range(16):
            files = [{"text": x, "cap": rng.randrange(10)} for x in texts]
            expected = []
            for order, sizes, length in rows:
                over = [
                    n - f["cap"]
                    for n, f in zip(sizes, files, strict=True)
                    if n > f["cap"]
                ]
                expected.append(
                    (len(over), sum(over), length + sum(sizes), length, order, sizes)
                )
            out = solve({"atoms": atoms, "files": files}, objective="shared")["plan"]
            keys = ("misses", "excess", "total", "dictionary_bytes", "order", "sizes")
            self.assertEqual(tuple(out[key] for key in keys), min(expected))
