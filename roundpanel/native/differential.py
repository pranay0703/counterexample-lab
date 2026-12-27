"""Exercise compiled interval arithmetic against enumeration and known counts."""

import argparse
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from native import (  # noqa: E402
    compare_kernels,
    compare_panels,
    compare_ranks,
    count,
    encode,
)

from roundpanel import evaluate, trees  # noqa: E402


def check(ok, context):
    if not ok:
        raise RuntimeError(context)


def compare(engine, panel):
    width = len(panel[0]["x"])
    states = Counter(
        tuple(evaluate(t, list(map(float, row["x"]))).hex() for row in panel)
        for t in trees(0, width)
    )
    target = tuple(float(row["sum"]).hex() for row in panel)
    r = count(panel, engine)
    check(r["compatible_count"] == states[target], f"wrong multiplicity for {panel}")
    check(
        r["root_signatures"] == len(states),
        f"signatures merged incorrectly for {panel}",
    )
    check((r["witness"] is not None) == bool(states[target]), "wrong witness status")
    for k, n in enumerate(r["prefix_matches"], 1):
        expected = sum(value for key, value in states.items() if key[:k] == target[:k])
        check(n == expected, "wrong prefix multiplicity")
    return r


def generated():
    rng = random.Random(607)
    h = float(2**54)
    small = math.ulp(0.0)
    choices = [-h, h, -1e16, 1e16, -4.0, -1.0, 1.0, 2.0, 0.0, -0.0, small, -small]
    for n in range(2, 9):
        for _ in range(16):
            target = rng.choice(trees(0, n))
            rows = []
            for _ in range(rng.randint(1, 5)):
                x = rng.choices(choices, k=n)
                shape = rng.choice(trees(0, n)) if rng.randrange(4) == 0 else target
                rows.append({"x": x, "sum": evaluate(shape, x)})
            if rng.randrange(5) == 0:
                rows[0]["sum"] = rng.choice(choices)
            yield rows


def analytic(engine):
    # The first two leaves must be siblings in row one. Otherwise the +1
    # rounds away before cancellation. Reverse the constraint at the other end.
    x = [2**54, -(2**54), 1] + [0] * 34
    r = count([{"x": x, "sum": 1}, {"x": x[::-1], "sum": 1}], engine)
    # Contract the two forced pairs. Every remaining ordered tree is legal.
    check(r["compatible_count"] == math.comb(68, 34) // 35, "wrong contracted count")
    # An exact binary64 tie must never be mistaken for an approximate match.
    r = count([{"x": [-0.0] * 37, "sum": 0.0}], engine)
    check(r["compatible_count"] == 0, "lost sign of zero in a wide panel")


def reject_bad_inputs(engine):
    for data in [
        "",
        "1 38\n",
        "1 2\n0 0 0",
        "1 2\n" + "0000000000000000 " * 4,
        "1 2\n7ff0000000000000 " + "0000000000000000 " * 2,
        "1 2\n7fefffffffffffff 7fefffffffffffff 0000000000000000",
    ]:
        p = subprocess.run(
            [engine], input=data, text=True, capture_output=True, timeout=10
        )
        check(
            p.returncode == 1 and not p.stdout and p.stderr,
            "malformed or overflowing request accepted",
        )


def check_groups(engine, panels):
    groups = [
        ([r["x"] for r in rows], {"total": [r["sum"] for r in rows]})
        for rows in panels[::16]
    ]
    grouped = compare_panels(groups, engine)
    for result, (inputs, targets) in zip(grouped, groups, strict=True):
        check(
            result == compare_kernels(inputs, targets, engine), "group order mismatch"
        )
    good = encode(panels[0]) + "0\n"
    for data in [
        "0",
        "9",
        "2\n" + good,
        "1\n" + good + "x",
        "1\n" + encode(panels[0]) + "32",
    ]:
        run = subprocess.run(
            [engine, "--panels"], input=data, text=True, capture_output=True, timeout=10
        )
        check(run.returncode == 1 and not run.stdout, "incomplete group accepted")


def main(engine):
    panels = list(generated())
    panels.extend(
        json.loads((ROOT / name).read_text())
        for name in ["small.json", "contradiction.json"]
    )
    for panel in panels:
        compare(engine, panel)
    for panel in panels:
        original = [row["sum"] for row in panel]
        targets = {
            "first": original,
            "second": [-x for x in original],
            "duplicate": original,
        }
        batch = compare_kernels([row["x"] for row in panel], targets, engine)
        dense = compare_ranks([row["x"] for row in panel], targets, engine)
        for name, values in targets.items():
            for field in ("searched", "compatible_count", "prefix_matches"):
                check(
                    batch[name][field] == dense[name][field],
                    f"rank mismatch at {field}",
                )
            comparison = [
                dict(row, sum=y) for row, y in zip(panel, values, strict=True)
            ]
            check(batch[name] == count(comparison, engine), "batch/singleton mismatch")
    from field.station import read

    archived = json.loads((ROOT / "field/macos-arm64.json").read_text())
    targets = {
        k: list(map(float.fromhex, v)) for k, v in archived["outputs_hex"].items()
    }
    rows = read()
    all_years = compare_kernels(rows, targets, engine)
    dense = compare_ranks(rows, targets, engine)
    for name, report in all_years.items():
        check(
            dense[name]["prefix_matches"] == report["prefix_matches"],
            "dense prefix mismatch",
        )
        check(
            report["prefix_matches"] == archived["all_years"][name],
            "wrong archived prefix count",
        )
    for group, i in enumerate(range(0, len(rows), 8)):
        window = compare_kernels(
            rows[i : i + 8], {k: v[i : i + 8] for k, v in targets.items()}, engine
        )
        for name, report in window.items():
            check(
                report["compatible_count"] == archived["compatible"][name][group],
                "wrong archived window count",
            )
    from field.scale import paired_rows, split

    long = json.loads((ROOT / "field/scale-arm64.json").read_text())
    target = {
        name: list(map(float.fromhex, v)) for name, v in long["outputs_hex"].items()
    }
    together = compare_panels(split(paired_rows(), target, 2), engine)
    for actual, stored in zip(together, long["panels"], strict=True):
        for key, report in actual.items():
            for field in ("states", "combinations", "root_signatures"):
                check(report[field] == stored[field], "wrong interval work counter")
            check(
                report["compatible_count"] == stored["matches"][key],
                "wrong 24-month count",
            )
    check_groups(engine, panels)
    analytic(engine)
    reject_bad_inputs(engine)
    stress = json.loads((ROOT / "stress.json").read_text())
    r = count(stress, engine)
    check(
        r["compatible_count"] == 442367799377597853 and r["root_signatures"] == 1624,
        "width-37 stress regression",
    )
    check(r == count(stress, engine), "unstable representative tree or metrics")
    print(
        f"{len(panels)} enumerated panels, 3 wide panels and 6 rejection cases passed"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    main(parser.parse_args().engine.resolve())
