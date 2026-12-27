"""Compile the smallest sidecar for a deterministic event projection upgrade."""

import argparse
import json
import sys
from collections import deque
from pathlib import Path

DEMO = {
    "old": {
        "initial": "open",
        "steps": {
            "open": {"flag": "open", "ship": "closed"},
            "closed": {"flag": "closed", "ship": "closed"},
        },
    },
    "new": {
        "initial": "ordinary",
        "steps": {
            "ordinary": {"flag": "flagged", "ship": "sent"},
            "flagged": {"flag": "flagged", "ship": "audit"},
            "sent": {"flag": "sent", "ship": "sent"},
            "audit": {"flag": "audit", "ship": "audit"},
        },
        "read": {
            "ordinary": "open",
            "flagged": "open",
            "sent": "done",
            "audit": "review",
        },
    },
}


def labels(xs):
    return all(isinstance(x, str) and 1 <= len(x) <= 128 for x in xs)


def validate(spec):
    alphabet = None
    for name in ("old", "new"):
        model = spec[name]
        steps = model["steps"]
        if (
            not isinstance(steps, dict)
            or not labels(steps)
            or not 1 <= len(steps) <= 64
        ):
            raise ValueError(f"{name} needs 1..64 named states")
        if model["initial"] not in steps:
            raise ValueError(f"unknown {name} initial state")
        for state, row in steps.items():
            if not isinstance(row, dict) or not labels(row) or not 1 <= len(row) <= 16:
                raise ValueError(f"{name}.{state} needs 1..16 named events")
            if alphabet is None:
                alphabet = set(row)
            if set(row) != alphabet or any(dest not in steps for dest in row.values()):
                raise ValueError(
                    f"{name}.{state} must cover the shared alphabet with legal targets"
                )
    read = spec["new"]["read"]
    if (
        not isinstance(read, dict)
        or set(read) != set(spec["new"]["steps"])
        or not labels(read.values())
    ):
        raise ValueError("new.read needs one nonempty string per new state")
    return sorted(alphabet)


def residuals(steps, read, events):
    """Two states stay together iff every finite continuation reads alike."""
    classes = {state: 0 for state in steps}
    while True:
        groups = {}
        refined = {}
        for state in sorted(steps):
            signature = (read[state], tuple(classes[steps[state][e]] for e in events))
            refined[state] = groups.setdefault(signature, len(groups))
        if refined == classes:
            return refined
        classes = refined


def reachable(start, advance, events):
    """Yield a shortest-path tree using a single backlink per pair."""
    queue = deque([(start, None, None, 0)])
    seen = {start}
    while queue:
        pair, previous, event, depth = queue.popleft()
        yield pair, previous, event, depth
        for symbol in events:
            target = advance(pair, symbol)
            if target not in seen:
                seen.add(target)
                queue.append((target, pair, symbol, depth + 1))


def word_for(links, pair):
    word = []
    while links[pair] is not None:
        pair, event = links[pair]
        word.append(event)
    return word[::-1]


def compile_upgrade(spec):
    events = validate(spec)
    old, new = spec["old"], spec["new"]
    a, b, read = old["steps"], new["steps"], new["read"]
    classes = residuals(b, read, events)

    def advance(pair, event):
        x, y = pair
        return a[x][event], b[y][event]

    # Class numbers are local to the old state. Reuse the same tag elsewhere.
    tags = {}
    representatives = {}
    links = {}
    depths = {}
    start = old["initial"], new["initial"]

    def location(x, y):
        return x, tags[x][classes[y]]

    for (x, y), previous, event, depth in reachable(start, advance, events):
        bucket = tags.setdefault(x, {})
        if classes[y] not in bucket:
            bucket[classes[y]] = len(bucket)
            key = location(x, y)
            representatives[key] = y
            links[key] = None if previous is None else (location(*previous), event)
            depths[key] = depth

    rows = []
    for key, y in representatives.items():
        x, _ = key
        via = links[key]
        rows.append(
            {
                "at": list(key),
                "via": None if via is None else {"from": list(via[0]), "event": via[1]},
                "read": read[y],
                "steps": {e: list(location(*advance((x, y), e))) for e in events},
            }
        )

    # Tags arrive in BFS order. At each old state the first two distinct
    # behavior classes therefore minimize the combined history length.
    candidates = (x for x in tags if len(tags[x]) >= 2)
    best = min(candidates, key=lambda x: depths[x, 0] + depths[x, 1], default=None)
    witness = None
    if best is not None:
        x = best
        y, z = representatives[x, 0], representatives[x, 1]

        def step_both(pair, e):
            return b[pair[0]][e], b[pair[1]][e]

        suffix_links = {}
        for pair, previous, event, _ in reachable((y, z), step_both, events):
            suffix_links[pair] = None if previous is None else (previous, event)
            lstate, rstate = pair
            if read[lstate] != read[rstate]:
                witness = {
                    "old_state": x,
                    "histories": [word_for(links, (x, i)) for i in (0, 1)],
                    "prefix_reads": [read[y], read[z]],
                    "suffix": word_for(suffix_links, pair),
                    "final_reads": [read[lstate], read[rstate]],
                }
                break

    count = max(map(len, tags.values()))
    return {
        "tag_count": count,
        "tag_bits": (count - 1).bit_length(),
        "initial": list(location(*start)),
        "rows": rows,
        "collision": witness,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", help="JSON file, '-' for stdin, or 'demo'")
    args = parser.parse_args()
    try:
        if args.spec == "demo":
            spec = DEMO
        else:
            text = (
                sys.stdin.read()
                if args.spec == "-"
                else Path(args.spec).read_text(encoding="utf-8")
            )
            spec = json.loads(text)
        print(json.dumps(compile_upgrade(spec), indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(f"invalid projection spec: {exc}")


if __name__ == "__main__":
    main()
