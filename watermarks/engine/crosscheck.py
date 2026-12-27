"""Run the Go engine against exhaustive Python enumeration on small streams."""

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import watermarks as ref  # noqa: E402


def scenario(rng):
    producers = {str(i): [] for i in range(rng.randint(2, 4))}
    # Build one valid total order so that any added before edges preserve a DAG.
    order = []
    active = dict.fromkeys(producers, True)
    mark = dict.fromkeys(producers, 0)
    names = list(producers)
    names += rng.choices(names, k=rng.randint(1, 8 - len(names)))
    rng.shuffle(names)
    for i, source in enumerate(names):
        name = f"e{i}"
        order.append(name)
        r = rng.random()
        if not active[source]:
            event = [name, "resume"]
            active[source] = True
        elif r < 0.15:
            event = [name, "idle"]
            active[source] = False
        elif r < 0.52:
            mark[source] = rng.randint(max(3, mark[source]), 10)
            event = [name, "mark", mark[source]]
        else:
            event = [name, "data", rng.randrange(8), rng.randint(-3, 3)]
        producers[source].append(event)
    before = [sorted(rng.sample(order, 2)) for _ in range(rng.randrange(3))]
    fences = [
        [*rng.sample(order, 2), rng.randint(1, 4)] for _ in range(rng.randrange(7))
    ]
    return {"ends": [3, 8], "producers": producers, "before": before, "fences": fences}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def check(spec, result, losses):
    stream = ref.Stream(spec)
    runs = stream.schedules()
    fences = spec.get("fences", [])
    dropped = {
        name: 0 for name, (_, kind, _) in stream.events.items() if kind == "data"
    }
    for run in runs:
        for name in run.lost:
            dropped[name] += 1
    require(
        losses["schedules"] == len(runs) and losses["dropped_orders"] == dropped,
        "per-record losses",
    )
    expected = ref.attainable(stream, runs)
    plan = ref.plan(stream, runs, fences)
    for field in ("schedules", "lossless"):
        require(result[field] == expected[field], field)

    def replay(witness):
        run = stream.replay(witness["order"])
        require(list(run.totals) == witness["totals"], "witness totals")
        require(list(run.lost) == witness["dropped"], "dropped records")
        return run

    outputs = [
        (replay(row["witness"]).totals, row["count"]) for row in result["outputs"]
    ]
    require(
        outputs
        == [(row["witness"]["totals"], row["count"]) for row in expected["outputs"]],
        "joint output counts",
    )
    for i, (row, control) in enumerate(
        zip(result["bounds"], expected["bounds"], strict=True)
    ):
        require(row["end"] == control["end"], "window end")
        for side in ("min", "max"):
            require(
                replay(row[side]).totals[i] == control[side]["totals"][i],
                "extremal record",
            )

    def satisfied(witness, loss):
        run = replay(witness)
        require(bool(run.lost) == loss, "witness loss classification")
        return {
            i
            for i, (a, b, _) in enumerate(fences)
            if run.order.index(a) < run.order.index(b)
        }

    got = result["plan"]
    require(
        got["status"] == plan["status"] and got["plans"] == plan["plans"], "fence audit"
    )
    if plan["status"] == "lossless":
        for field in ("selected", "cost", "schedules"):
            require(got[field] == plan[field], field)
        chosen = set(got["selected"])
        require(chosen <= satisfied(got["example"], False), "selected fences")
        require(
            [d["without"] for d in got["drop_tests"]] == got["selected"],
            "missing drop tests",
        )
        for d in got["drop_tests"]:
            require(
                chosen - satisfied(d["loss"], True) == {d["without"]},
                "fence removal witness",
            )
    else:
        for a, b in zip(
            got["maximal_conflicts"], plan["maximal_conflicts"], strict=True
        ):
            require(
                a["satisfied"] == b["satisfied"]
                and set(a["satisfied"]) == satisfied(a["loss"], True),
                "maximal conflict",
            )


def check_batch(engine, folder):
    split = HERE / "stress.json"
    fallback = HERE.parent / "delayed.json"
    for mode in ("--losses", "--marginals"):
        singles = [
            json.loads(subprocess.check_output([engine, mode, path], timeout=10))
            for path in (split, fallback)
        ]
        if mode == "--marginals":
            require(singles[0].get("method") == "split", "missing split path")
            require("method" not in singles[1], "idle producer needs cursor search")
        result = json.loads(
            subprocess.check_output([engine, mode, split, fallback], timeout=10)
        )
        require(result == singles, "mixed batch differs from individual reports")

        full = json.loads(
            subprocess.check_output([engine, mode, *([fallback] * 256)], timeout=10)
        )
        require(full == [singles[1]] * 256, "full batch changed the result")
        bad = folder / "invalid.json"
        bad.write_text("{")
        for paths in ([split, bad], [fallback] * 257, []):
            failed = subprocess.run(
                [engine, mode, *paths], capture_output=True, timeout=10
            )
            require(
                failed.returncode != 0 and not failed.stdout and failed.stderr,
                "invalid batch must fail without partial output",
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    args = p.parse_args()
    rng = random.Random(2045)
    specs = [
        json.loads(f.read_text())
        for f in [HERE.parent / "delayed.json", HERE / "medium.json"]
    ]
    specs.extend(scenario(rng) for _ in range(128))
    with TemporaryDirectory() as path:
        check_batch(args.binary.resolve(), Path(path))
        source = Path(path) / "case.json"
        for i, spec in enumerate(specs):
            source.write_text(json.dumps(spec))
            try:
                result = json.loads(
                    subprocess.check_output([args.binary.resolve(), source], timeout=10)
                )
                losses = json.loads(
                    subprocess.check_output(
                        [args.binary.resolve(), "--losses", source], timeout=10
                    )
                )
                check(spec, result, losses)
            except (ValueError, subprocess.SubprocessError) as exc:
                raise RuntimeError(f"case {i}: {spec}") from exc
    print(
        f"{len(specs)} scenarios matched Python counts, fence optima and witness replay."
    )


if __name__ == "__main__":
    main()
