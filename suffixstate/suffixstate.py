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


def separation_depths(new, events):
    """Shortest suffix lengths by reverse reachability from unequal reads."""
    steps, read = new["steps"], new["read"]
    previous = {}
    distances = {}
    for x in steps:
        for y in steps:
            if read[x] != read[y]:
                distances[x, y] = 0
            else:
                for event in events:
                    target = steps[x][event], steps[y][event]
                    previous.setdefault(target, []).append((x, y))
    pending = deque(distances)
    while pending:
        pair = pending.popleft()
        for source in previous.get(pair, ()):
            if source not in distances:
                distances[source] = distances[pair] + 1
                pending.append(source)
    return distances


def verify(spec, plan):
    """Check a saved table for every finite history, including shortest explanations."""
    events = validate(spec)
    old, new = spec["old"], spec["new"]
    count = plan["tag_count"]
    if (
        type(count) is not int
        or not 1 <= count <= len(new["steps"])
        or type(plan["tag_bits"]) is not int
        or plan["tag_bits"] != (count - 1).bit_length()
    ):
        raise ValueError("invalid tag budget")

    def key(pair):
        if not (
            isinstance(pair, list)
            and len(pair) == 2
            and pair[0] in old["steps"]
            and type(pair[1]) is int
            and 0 <= pair[1] < count
        ):
            raise ValueError("invalid snapshot or tag")
        return tuple(pair)

    initial = key(plan["initial"])
    rows = {}
    for row in plan["rows"]:
        at = key(row["at"])
        if (
            at in rows
            or not isinstance(row["steps"], dict)
            or set(row["steps"]) != set(events)
        ):
            raise ValueError("duplicate row or incomplete transition table")
        rows[at] = row
    if initial not in rows or initial[0] != old["initial"]:
        raise ValueError("invalid initial location")
    for row in rows.values():
        if any(key(dest) not in rows for dest in row["steps"].values()):
            raise ValueError("missing destination")

    # Traverse the submitted table and the actual new projection in lockstep.
    # A pair is visited once even if infinitely many histories reach it.
    start = (initial, new["initial"])

    # An incorrect legacy transition can lead to a pair already seen via
    # another route. Queue one separate failure node at the correct depth.
    wrong_snapshot = object()

    def advance(pair, event):
        at, state = pair
        target = tuple(rows[at]["steps"][event])
        if target[0] != old["steps"][at[0]][event]:
            return wrong_snapshot
        return target, new["steps"][state][event]

    histories, depth, representative = {}, {}, {}
    for pair, prev, event, length in reachable(start, advance, events):
        histories[pair] = None if prev is None else (prev, event)
        if pair is wrong_snapshot:
            raise ValueError(f"wrong snapshot after {word_for(histories, pair)!r}")
        at, state = pair
        if rows[at]["read"] != new["read"][state]:
            raise ValueError(f"projection differs after {word_for(histories, pair)!r}")
        depth.setdefault(at, length)
        representative.setdefault(at, state)
    if depth.keys() != rows.keys():
        raise ValueError("unreachable rows")

    earlier = set()
    for at, row in rows.items():
        via = row["via"]
        if at == initial:
            if via is not None:
                raise ValueError("initial row needs a null via")
        else:
            if not isinstance(via, dict):
                raise ValueError("missing path")
            parent = key(via["from"])
            if (
                parent not in earlier
                or rows[parent]["steps"].get(via["event"]) != row["at"]
                or depth[parent] + 1 != depth[at]
            ):
                raise ValueError("invalid shortest path")
        earlier.add(at)

    distances = separation_depths(new, events)
    buckets = {}
    for at in rows:
        buckets.setdefault(at[0], []).append(at)
    best = None
    for group in buckets.values():
        for a, b in combinations(group, 2):
            if (representative[a], representative[b]) not in distances:
                raise ValueError("two tags have indistinguishable futures")
            total = depth[a] + depth[b]
            if best is None or total < best:
                best = total
    lower = max(map(len, buckets.values()))
    if lower != count:
        raise ValueError("unused tag capacity")

    def follow(model, word, state=None):
        if not isinstance(word, list):
            raise ValueError("expected event array")
        if state is None:
            state = model["initial"]
        for e in word:
            state = model["steps"][state][e]
        return state

    witness = plan["collision"]
    if best is None:
        if witness is not None:
            raise ValueError("spurious collision")
    else:
        left, right = witness["histories"]
        pair = follow(new, left), follow(new, right)
        suffix = witness["suffix"]
        if (
            not follow(old, left) == follow(old, right) == witness["old_state"]
            or len(left) + len(right) != best
            or distances.get(pair) != len(suffix)
            or [new["read"][s] for s in pair] != witness["prefix_reads"]
            or [new["read"][follow(new, suffix, s)] for s in pair]
            != witness["final_reads"]
            or witness["final_reads"][0] == witness["final_reads"][1]
        ):
            raise ValueError("invalid or nonminimal collision")
    return {
        "status": "verified",
        "reachable_pairs": len(histories),
        "minimum_tags": lower,
        "minimum_history_sum": best,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", help="JSON file, '-' for stdin, or 'demo'")
    parser.add_argument(
        "--verify",
        type=Path,
        metavar="PLAN",
        help="check a compiled table against the source models",
    )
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
        if args.verify:
            result = verify(spec, json.loads(args.verify.read_text(encoding="utf-8")))
        else:
            result = compile_upgrade(spec)
        print(json.dumps(result, indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(f"invalid projection spec: {exc}")


if __name__ == "__main__":
    main()
