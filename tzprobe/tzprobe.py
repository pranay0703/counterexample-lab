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


def observe(root, spec):
    name = Path(spec["zone"])
    if name.is_absolute() or ".." in name.parts:
        raise ValueError("expected a relative zone name")
    wall = datetime.fromisoformat(spec["start"])
    length = spec["weeks"]
    if type(length) is not int or not 1 <= length <= 104:
        raise ValueError("weeks must be in 1..104")
    with (root / name).open("rb") as f:
        zone = ZoneInfo.from_file(f)
    return tuple(instants(wall + timedelta(weeks=i), zone) for i in range(length))


def fingerprint(panel, base):
    roots, specs = panel["releases"], panel["probes"]
    if (
        not isinstance(roots, dict)
        or not 2 <= len(roots) <= 12
        or not isinstance(specs, list)
        or not 1 <= len(specs) <= 18
    ):
        raise ValueError("expected 2..12 releases and 1..18 probes")
    signatures = {v: [observe(base / d, s) for s in specs] for v, d in roots.items()}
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

    def cover(indices):
        mask = 0
        for i in indices:
            mask |= masks[i]
        return mask

    chosen = next(
        idx
        for k in range(len(specs) + 1)
        for idx in combinations(range(len(specs)), k)
        if cover(idx) == target
    )
    classes = {}
    for v, sig in signatures.items():
        classes.setdefault(tuple(sig), []).append(v)

    return {
        "chosen": chosen,
        "indistinguishable": [vs for vs in classes.values() if len(vs) > 1],
        "observations": {v: [sig[i] for i in chosen] for v, sig in signatures.items()},
        "pairs_separated": [
            [p for j, p in enumerate(pairs) if mask >> j & 1] for mask in masks
        ],
    }


def run(path):
    return fingerprint(json.loads(path.read_text()), path.parent)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", help="JSON file or demo")
    arg = parser.parse_args().panel
    try:
        print(
            json.dumps(
                run(
                    Path(__file__).with_name("panel.json")
                    if arg == "demo"
                    else Path(arg)
                ),
                indent=2,
            )
        )
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.error(str(exc))
