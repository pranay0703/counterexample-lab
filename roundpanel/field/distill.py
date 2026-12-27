"""Keep the fewest observations that preserve every surviving addition tree."""

import argparse
import json
import sys
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from field.experiment import ordered_tree, tree_bits  # noqa: E402
from field.station import DIGEST, YEARS, read  # noqa: E402
from native import replay_postfix  # noqa: E402


def minimal_conflicts(masks):
    """An observation hitting a subset of a conflict also hits its supersets."""
    kept = []
    for mask in sorted(set(masks) - {0}, key=lambda m: (m.bit_count(), m)):
        if not any(smaller & mask == smaller for smaller in kept):
            kept.append(mask)
    return tuple(kept)


def minimum_rows(conflicts):
    """Enumerate tied minima for the frozen archive, branching on a surviving tree."""

    @cache
    def solve(pending):
        if not pending:
            return ((),)
        options = pending[0]
        best = set()
        size = len(YEARS) + 1
        while options:
            bit = options & -options
            options ^= bit
            rest = tuple(item for item in pending if not item & bit)
            tails = solve(rest)
            length = len(tails[0]) + 1
            if length < size:
                best.clear()
                size = length
            if length == size:
                for tail in tails:
                    best.add(tuple(sorted((bit.bit_length() - 1, *tail))))
        return tuple(sorted(best))

    try:
        return solve(conflicts)
    finally:
        solve.cache_clear()


def distill(bits, rows, targets):
    import numpy as np

    wanted = np.asarray(targets, dtype=np.float64).view(np.uint64)
    if bits.shape[0] != len(targets) or len(targets) != len(YEARS):
        raise ValueError("expected one observation per year")
    # Each column corresponds to a fixed tree rank. Bit i marks disagreement
    # with year i. Zero columns are the survivors and impose no obligation.
    mismatch = (bits != wanted[:, None]).T.copy()
    packed = np.packbits(mismatch, axis=1, bitorder="little")
    masks = packed.view("<u4").ravel().tolist()
    conflicts = minimal_conflicts(masks)
    optima = minimum_rows(conflicts)
    for subset in optima:
        retained = sum(1 << i for i in subset)
        if any(mask and not mask & retained for mask in masks):
            raise RuntimeError("compression admitted an extra tree")
    selected = optima[0]
    mandatory = sorted(set.intersection(*map(set, optima)))
    chosen = sum(1 << i for i in selected)
    counterexamples = []
    for i in selected:
        ranks = [j for j, mask in enumerate(masks) if mask & chosen == 1 << i]
        if not ranks:
            raise RuntimeError("selected row has no necessity witness")
        rank = ranks[0]
        tokens = ordered_tree(0, len(rows[i]), rank)
        # Re-evaluate the witness using scalar arithmetic. Removing year i
        # admits this tree, while keeping it excludes the tree.
        differing = float(bits[i, rank].view(np.float64))
        if differing.hex() == targets[i].hex():
            raise RuntimeError("invalid witness for omitted year")
        panel = [
            {"x": rows[j], "sum": differing if j == i else targets[j]} for j in selected
        ]
        replay_postfix(panel, tokens)
        counterexamples.append(
            {
                "omit": YEARS[i],
                "extra_trees": len(ranks),
                "postfix": tokens,
                "predicted": differing.hex(),
                "observed": targets[i].hex(),
            }
        )
    return {
        "surviving_trees": masks.count(0),
        "minimal_conflicts": len(conflicts),
        "years": [YEARS[i] for i in selected],
        "mandatory": [YEARS[i] for i in mandatory],
        "minimum_subsets": [[YEARS[i] for i in option] for option in optima],
        "drop_witnesses": counterexamples,
    }


def archive():
    source = json.loads((HERE / "macos-arm64.json").read_text())
    if source["fixture_sha256"] != DIGEST:
        raise ValueError("observation archive mismatch")
    rows = read()
    bits = tree_bits(rows)
    answers = {}
    for name, values in source["outputs_hex"].items():
        result = distill(bits, rows, list(map(float.fromhex, values)))
        if result["surviving_trees"] != source["all_years"][name][-1]:
            raise ValueError(f"survivor count changed for {name}")
        answers[name] = result
    return answers


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--summary", action="store_true", help="omit per-year witnesses")
    args = p.parse_args()
    answers = archive()
    if args.summary:
        for entry in answers.values():
            del entry["drop_witnesses"]
            entry["minimum_subsets"] = len(entry["minimum_subsets"])
    print(json.dumps(answers, indent=2))
