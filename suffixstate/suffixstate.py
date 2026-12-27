"""Compile the smallest sidecar for a deterministic event projection upgrade."""

import argparse
import json
import sys
from collections import deque
from itertools import combinations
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
    return all(isinstance(x, str) and x for x in xs)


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
    """BFS yields the lexicographically first shortest word per pair."""
    queue = deque([(start, ())])
    seen = {start}
    while queue:
        pair, word = queue.popleft()
        yield pair, word
        for event in events:
            target = advance(pair, event)
            if target not in seen:
                seen.add(target)
                queue.append((target, word + (event,)))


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
    for (x, y), word in reachable((old["initial"], new["initial"]), advance, events):
        bucket = tags.setdefault(x, {})
        if classes[y] not in bucket:
            tag = len(bucket)
            bucket[classes[y]] = tag
            representatives[x, tag] = (y, word)

    def location(x, y):
        return [x, tags[x][classes[y]]]

    rows = []
    for (x, tag), (y, word) in representatives.items():
        rows.append(
            {
                "at": [x, tag],
                "example": list(word),
                "read": read[y],
                "steps": {e: location(*advance((x, y), e)) for e in events},
            }
        )

    # Minimize combined history length first. A shortest distinguishing suffix
    # may be empty if the two snapshots already disagree at migration time.
    candidates = (
        (len(u) + len(v), u, v, x, y, z)
        for x, bucket in tags.items()
        for i, j in combinations(bucket.values(), 2)
        for y, u in [representatives[x, i]]
        for z, v in [representatives[x, j]]
    )
    best = min(candidates, default=None)
    witness = None
    if best is not None:
        _, u, v, x, y, z = best

        def step_both(pair, e):
            return b[pair[0]][e], b[pair[1]][e]

        for (lstate, rstate), suffix in reachable((y, z), step_both, events):
            if read[lstate] != read[rstate]:
                witness = {
                    "old_state": x,
                    "histories": [list(u), list(v)],
                    "prefix_reads": [read[y], read[z]],
                    "suffix": list(suffix),
                    "final_reads": [read[lstate], read[rstate]],
                }
                break

    count = max(map(len, tags.values()))
    return {
        "tag_count": count,
        "tag_bits": (count - 1).bit_length(),
        "initial": location(old["initial"], new["initial"]),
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
