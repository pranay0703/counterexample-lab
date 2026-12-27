"""Recheck launch sensitivity with a loaded rank kernel and two NumPy challengers."""

import argparse
import json
import math
import platform
import sys
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from field.experiment import ordered_tree, tree_bits  # noqa: E402
from field.rank_trial import filter_numpy  # noqa: E402
from field.resident import load  # noqa: E402
from field.station import DIGEST, read  # noqa: E402
from native import compare_ranks, verify  # noqa: E402


def preallocate(rows, batch):
    """Write rank blocks to their final locations, optionally across all starts."""
    import numpy as np

    a = np.asarray(rows, dtype=np.float64, order="C")
    m, n = a.shape
    if not 2 <= n <= 12 or not 1 <= m <= 32:
        raise ValueError("expected 1..32 rows of width 2..12")
    # values[w] has axes (row, starting column, tree rank). All intervals
    # of width w have the same number of ranks and the same split offsets.
    values = {1: a[:, :, None]}
    for w in range(2, n + 1):
        starts = n - w + 1
        trees = math.comb(2 * w - 2, w - 1) // w
        out = np.empty((m, starts, trees))
        offset = 0
        for split in range(1, w):
            left = values[split][:, :starts]
            right = values[w - split][:, split:]
            nl, nr = left.shape[-1], right.shape[-1]
            stop = offset + nl * nr
            dest = out[:, :, offset:stop].reshape(m, starts, nl, nr)
            if batch:
                np.add(left[:, :, :, None], right[:, :, None, :], out=dest)
            else:
                for i in range(starts):
                    np.add(left[:, i, :, None], right[:, i, None, :], out=dest[:, i])
            offset = stop
        values[w] = out
    return values[n][:, 0].view(np.uint64)


def challenge(rows, targets, batch):
    """Share repeated target searches and skip a full arange + gather on row one."""
    return match(rows, targets, preallocate(rows, batch))


def match(rows, targets, sums):
    """Filter already constructed root values for one independent panel."""
    import numpy as np

    n = len(rows[0])
    reports, seen = {}, {}
    for name, observations in targets.items():
        wanted = np.asarray(observations, dtype=np.float64).view(np.uint64)
        key = wanted.tobytes()
        if key not in seen:
            active = np.flatnonzero(sums[0] == wanted[0])
            prefix = [len(active)]
            for row, v in zip(sums[1:], wanted[1:], strict=True):
                if not len(active):
                    prefix.extend([0] * (len(rows) - len(prefix)))
                    break
                active = active[row[active] == v]
                prefix.append(len(active))
            seen[key] = (
                prefix,
                ordered_tree(0, n, int(active[0])) if len(active) else [],
            )
        prefix, postfix = seen[key]
        report = {
            "searched": sums.shape[1],
            "compatible_count": prefix[-1],
            "prefix_matches": prefix.copy(),
            "postfix": postfix,
        }
        panel = [{"x": x, "sum": y} for x, y in zip(rows, observations, strict=True)]
        report["witness"] = verify(panel, report)
        del report["postfix"]
        reports[name] = report
    return reports


def summary(samples):
    rounds = math.factorial(len(samples))
    if any(len(s) != rounds or min(s) <= 0 for s in samples.values()):
        raise ValueError("incomplete timing block")
    return {
        "median_ns": {k: median(s) for k, s in samples.items()},
        "faster_pairs": {
            left: {
                right: sum(a < b for a, b in zip(times, other, strict=True))
                for right, other in samples.items()
                if right != left
            }
            for left, times in samples.items()
        },
    }


def compare(engine, library, check):
    import numpy as np

    rows = read()
    source = json.loads((HERE / "macos-arm64.json").read_text())
    targets = {
        name: list(map(float.fromhex, hexes))
        for name, hexes in source["outputs_hex"].items()
    }
    # Agreement on every root bit pattern is stronger than agreement only
    # on the four target curves. Keep these checks outside the timed trials.
    expected = tree_bits(rows)
    for batch in (False, True):
        np.testing.assert_array_equal(preallocate(rows, batch), expected)
    root_values = expected.size
    del expected
    runners = {
        "resident": load(library),
        "subprocess": lambda x, y: compare_ranks(x, y, engine),
        "numpy_filter": filter_numpy,
        "numpy_out": lambda x, y: challenge(x, y, False),
        "numpy_batch": lambda x, y: challenge(x, y, True),
    }
    samples = {name: [] for name in runners}
    reference = None
    orders = [] if check else permutations(runners)
    for index, order in enumerate([tuple(runners), *orders]):
        for method in order:
            start = perf_counter_ns()
            reports = runners[method](rows, targets)
            elapsed = perf_counter_ns() - start
            for report in reports.values():
                report.pop("postfix", None)
            curves = {name: r["prefix_matches"] for name, r in reports.items()}
            if curves != source["all_years"]:
                raise ValueError(f"{method} disagrees with archived counts")
            if reference is None:
                reference = reports
            if reference != reports:
                raise ValueError(f"{method} disagrees on multiplicity or first tree")
            if index:
                samples[method].append(elapsed)
    facts = {
        "fixture_sha256": DIGEST,
        "targets": list(targets),
        "root_values_checked": root_values,
        "methods_in_permutation_order": list(runners),
        "validated_prefixes_per_query": len(rows) * len(targets),
    }
    if check:
        archive = json.loads((HERE / "resident-arm64.json").read_text())
        if list(archive["samples_ns"]) != list(runners):
            raise ValueError("runner order changed")
        for key, value in {**facts, **summary(archive["samples_ns"])}.items():
            if archive[key] != value:
                raise ValueError(f"archived {key} disagrees")
        return facts
    return {
        **facts,
        "environment": {
            "arch": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        **summary(samples),
        "samples_ns": samples,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True, help="trusted count CLI")
    parser.add_argument(
        "--library", type=Path, required=True, help="trusted rank library"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="check outputs and archived statistics only",
    )
    args = parser.parse_args()
    print(
        json.dumps(compare(args.engine.resolve(), args.library, args.check), indent=2)
    )
