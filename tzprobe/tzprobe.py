"""Select a smallest recurring calendar fingerprint for a panel of TZif trees."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path
from zoneinfo import ZoneInfo


def instants(wall, zone):
    """A gap is empty. A fold has two distinct round-tripping UTC instants."""
    if wall.tzinfo is not None:
        raise ValueError("provide naive local times without offsets")
    candidates = {wall.replace(tzinfo=zone, fold=i).astimezone(UTC) for i in (0, 1)}
    return tuple(
        t.isoformat()
        for t in sorted(candidates)
        if t.astimezone(zone).replace(tzinfo=None) == wall
    )


def observe(root, spec, *, zones=None, expanded=None):
    name = Path(spec["zone"])
    if name.is_absolute() or ".." in name.parts:
        raise ValueError("expected a relative zone name")
    wall = datetime.fromisoformat(spec["start"])
    length = spec["weeks"]
    if type(length) is not int or not 1 <= length <= 104:
        raise ValueError("weeks must be in 1..104")
    if wall.tzinfo is not None:
        raise ValueError("provide naive local times without offsets")
    zones = {} if zones is None else zones
    expanded = {} if expanded is None else expanded
    path = root / name
    if path not in zones:
        with path.open("rb") as f:
            zones[path] = ZoneInfo.from_file(f)
    zone = zones[path]

    def lookup(when):
        key = (zone, when)
        if key not in expanded:
            expanded[key] = instants(when, zone)
        return expanded[key]

    return tuple(lookup(wall + timedelta(weeks=i)) for i in range(length))


def fingerprint(panel, base, *, tolerate_loss=False, reuse=True):
    roots, specs = panel["releases"], panel["probes"]
    if (
        not isinstance(roots, dict)
        or not 2 <= len(roots) <= 12
        or not isinstance(specs, list)
        or not 1 <= len(specs) <= 18
    ):
        raise ValueError("expected 2..12 releases and 1..18 probes")
    # Limit reuse to this immutable panel, so replacing a TZif file between
    # invocations never returns stale conversions.
    options = {"expanded": {}, "zones": {}} if reuse else {}
    signatures = {
        v: [observe(base / d, s, **options) for s in specs] for v, d in roots.items()
    }
    pairs = list(combinations(sorted(roots), 2))
    masks = [
        sum(
            1 << j
            for j, (a, b) in enumerate(pairs)
            if signatures[a][i] != signatures[b][i]
        )
        for i in range(len(specs))
    ]
    target = 0
    for mask in masks:
        target |= mask

    def cover(indices, *, redundant):
        once = twice = 0
        for i in indices:
            twice |= once & masks[i]
            once |= masks[i]
        return twice if redundant else once

    # A lost invitation removes all its weeks. A pair survives every
    # possible loss exactly when two distinct invitations separate it.
    uncovered = target & ~cover(range(len(specs)), redundant=True)
    candidates = []
    seen = {}
    for i, mask in enumerate(masks):
        # Distinct series with equal separation masks are interchangeable
        # for the objective, but a loss-resistant solution may need two.
        if not reuse or (mask and seen.get(mask, 0) < 1 + int(tolerate_loss)):
            candidates.append(i)
            seen[mask] = seen.get(mask, 0) + 1
    chosen = (
        None
        if tolerate_loss and uncovered
        else next(
            idx
            for k in range(len(candidates) + 1)
            for idx in combinations(candidates, k)
            if cover(idx, redundant=tolerate_loss) == target
        )
    )
    classes = {}
    for v, sig in signatures.items():
        classes.setdefault(tuple(sig), []).append(v)

    return {
        "chosen": chosen,
        "indistinguishable": [vs for vs in classes.values() if len(vs) > 1],
        "observations": None
        if chosen is None
        else {v: [sig[i] for i in chosen] for v, sig in signatures.items()},
        "fragile_pairs": [
            {
                "releases": pair,
                "only_probe": next(i for i, mask in enumerate(masks) if mask >> j & 1),
            }
            for j, pair in enumerate(pairs)
            if uncovered >> j & 1
        ],
        "pairs_separated": [
            [p for j, p in enumerate(pairs) if mask >> j & 1] for mask in masks
        ],
    }


def run(path, *, tolerate_loss=False):
    return fingerprint(
        json.loads(path.read_text()), path.parent, tolerate_loss=tolerate_loss
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", help="JSON file or demo")
    parser.add_argument(
        "--survive-one-loss",
        action="store_true",
        help="preserve all available distinctions after any one missing series",
    )
    args = parser.parse_args()
    arg = args.panel
    try:
        print(
            json.dumps(
                run(
                    Path(__file__).with_name("panel.json")
                    if arg == "demo"
                    else Path(arg),
                    tolerate_loss=args.survive_one_loss,
                ),
                indent=2,
            )
        )
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.error(str(exc))
