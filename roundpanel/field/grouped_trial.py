"""Replay both short-panel shapes with an integer audit of every root value."""

import argparse
import json
import platform
import sys
from itertools import permutations
from pathlib import Path
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from field.resident import load  # noqa: E402
from field.resident_trial import challenge, match, preallocate, summary  # noqa: E402
from field.scale import on_lattice, split  # noqa: E402
from field.station import DIGEST, read  # noqa: E402
from integer_oracle import nearest  # noqa: E402
from native import compare_panels  # noqa: E402


def integer_roots(row):
    """Rank all trees on this station's 2**-44 grid with exact integer rounding."""
    n = len(row)
    values = {(i, i + 1): [on_lattice(x)] for i, x in enumerate(row)}
    for width in range(2, n + 1):
        for i in range(n - width + 1):
            end = i + width
            values[i, end] = [
                nearest(left + right)
                for j in range(i + 1, end)
                for left in values[i, j]
                for right in values[j, end]
            ]
    return values[0, n]


def audit(rows, groups, targets, source):
    import numpy as np

    bits = preallocate(rows, True)
    for row, values in zip(rows, bits, strict=True):
        exact = np.array(integer_roots(row), dtype=np.uint64)
        # Each addition rounded to 53 bits, so conversion back is lossless.
        expected = np.ldexp(exact.astype(np.float64), -44).view(np.uint64)
        np.testing.assert_array_equal(values, expected)
    annual = match(rows, targets, bits)
    if {k: v["prefix_matches"] for k, v in annual.items()} != source["all_years"]:
        raise ValueError("full-panel archive mismatch")
    result = [
        match(x, t, block)
        for (x, t), block in zip(groups, np.split(bits, 4), strict=True)
    ]
    if {k: [r[k]["compatible_count"] for r in result] for k in targets} != source[
        "compatible"
    ]:
        raise ValueError("grouped archive mismatch")
    return result


def compare(engine, library, check):
    import numpy as np

    source = json.loads((HERE / "macos-arm64.json").read_text())
    targets = {
        name: list(map(float.fromhex, values))
        for name, values in source["outputs_hex"].items()
    }
    rows = read()
    groups = split(rows, targets, 8)
    reference = audit(rows, groups, targets, source)
    resident = load(library)

    def combined():
        # One 32-row evaluation, four independent filters. No tree from an
        # earlier group is discarded before processing the next group.
        sections = np.split(preallocate(rows, True), 4)
        return [
            match(x, t, block) for (x, t), block in zip(groups, sections, strict=True)
        ]

    runners = {
        "resident": lambda: [resident(x, t) for x, t in groups],
        "shared_cli": lambda: compare_panels(groups, engine),
        "numpy_separate": lambda: [challenge(x, t, True) for x, t in groups],
        "numpy_shared": combined,
    }
    samples = {name: [] for name in runners}
    orders = [] if check else permutations(runners)
    for index, order in enumerate([tuple(runners), *orders]):
        for method in order:
            start = perf_counter_ns()
            panels = runners[method]()
            elapsed = perf_counter_ns() - start
            for panel, expected in zip(panels, reference, strict=True):
                if set(panel) != set(expected):
                    raise ValueError("missing or unexpected target")
                for key, report in panel.items():
                    for field, value in expected[key].items():
                        if method == "shared_cli" and field == "witness":
                            # Interval maps may return a different valid tree.
                            continue
                        if report[field] != value:
                            raise ValueError(f"{method} changed {key} {field}")
            if index:
                samples[method].append(elapsed)
    facts = {
        "fixture_sha256": DIGEST,
        "integer_roots_verified": len(rows) * 58786,
        "grouped_prefixes": [
            {k: r["prefix_matches"] for k, r in p.items()} for p in reference
        ],
        "methods_in_permutation_order": list(runners),
    }
    if check:
        archive = json.loads((HERE / "grouped-arm64.json").read_text())
        if list(archive["samples_ns"]) != list(runners):
            raise ValueError("method order drift")
        for key, value in {**facts, **summary(archive["samples_ns"])}.items():
            if archive[key] != value:
                raise ValueError(f"archive differs on {key}")
        return {
            "integer_roots_verified": facts["integer_roots_verified"],
            "groups": len(groups),
        }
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", type=Path, required=True, help="trusted count CLI")
    p.add_argument("--library", type=Path, required=True, help="trusted rank library")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    print(
        json.dumps(compare(args.engine.resolve(), args.library, args.check), indent=2)
    )
