"""Analyze crash observations and the information needed to recover a saved value."""

import argparse
import json
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import product
from pathlib import Path


@dataclass(frozen=True)
class Crash:
    visible: tuple[str, ...]
    eligible: frozenset[str]
    excluded_by: int
    acknowledged: int
    pending: int | None
    writes: int
    versions: tuple[int, ...]


def names(items):
    return (
        isinstance(items, list)
        and items
        and all(isinstance(s, str) and 1 <= len(s) <= 60 for s in items)
        and len(set(items)) == len(items)
    )


def validate(spec):
    slots = spec["initial"]
    saves = spec["saves"]
    barriers = spec["barriers"]
    if not isinstance(slots, dict) or not names(list(slots)) or len(slots) > 5:
        raise ValueError("expected 1..5 named slots")
    if not names(spec["readable"]) or not set(spec["readable"]) <= slots.keys():
        raise ValueError("list the payload slots in readable")
    if not isinstance(saves, list) or not 1 <= len(saves) <= 5:
        raise ValueError("expected 1..5 saves")
    labels = list(slots.values())
    for save in saves:
        if (
            not isinstance(save, list)
            or not save
            or any(not isinstance(w, list) or len(w) != 2 for w in save)
        ):
            raise ValueError("list [slot, label] writes per save")
        written = [w[0] for w in save]
        if not names(written) or not set(written) <= slots.keys():
            raise ValueError("write each known slot at most once per save")
        labels.extend(w[1] for w in save)
    if not all(isinstance(x, str) and 1 <= len(x) <= 60 for x in labels):
        raise ValueError("labels must be strings of 1..60 characters")
    count = sum(map(len, saves))
    if count > 12 or not isinstance(barriers, list) or len(barriers) > 12:
        raise ValueError("at most 12 writes and 12 barriers")
    for b in barriers:
        if type(b["after"]) is not int or not 1 <= b["after"] <= count:
            raise ValueError("after must be a one-based write index")
        if not names(b["flush"]) or not set(b["flush"]) <= slots.keys():
            raise ValueError("flush must name known slots")
        if type(b["cost"]) is not int or b["cost"] < 1:
            raise ValueError("expected positive integer barrier costs")


def crashes(spec):
    """Compile each unbarriered cut once, marking which flushes exclude it."""
    validate(spec)
    slots = list(spec["initial"])
    payloads = set(spec["readable"])
    issued = {name: [(0, label)] for name, label in spec["initial"].items()}
    required = {}
    writes = 0

    def cut(ack, pending=None):
        # Per-slot persistence is in order. Different slots can advance independently.
        for state in product(*issued.values()):
            versions = tuple(v for v, _ in state)
            visible = tuple(label for _, label in state)
            durable = dict(zip(slots, versions, strict=True))
            excluded = 0
            for i, minima in required.items():
                if any(durable[k] < v for k, v in minima.items()):
                    excluded |= 1 << i
            eligible = frozenset(k for k in payloads if durable[k] in (ack, pending))
            yield Crash(visible, eligible, excluded, ack, pending, writes, versions)

    yield from cut(0)
    for generation, save in enumerate(spec["saves"], 1):
        for slot, label in save:
            issued[slot].append((generation, label))
            writes += 1
            # A crash before the optional flush completes is always possible.
            yield from cut(generation - 1, generation)
            for i, b in enumerate(spec["barriers"]):
                if b["after"] == writes:
                    required[i] = {name: issued[name][-1][0] for name in b["flush"]}
        yield from cut(generation)


def evidence(slots, c):
    return {
        "after_write": c.writes,
        "acknowledged": c.acknowledged,
        "pending": c.pending,
        "durable_generations": dict(zip(slots, c.versions, strict=True)),
        "legal_reads": sorted(c.eligible),
    }


def analyze(spec, worlds, selected):
    """Intersect allowable reads for every indistinguishable observation class."""
    slots = list(spec["initial"])
    possible = {}
    exemplars = {}
    count = 0
    for c in worlds:
        if selected & c.excluded_by:
            continue
        count += 1
        choices = possible.setdefault(c.visible, set(spec["readable"]))
        if not choices <= c.eligible:
            exemplars.setdefault(c.visible, []).append(c)
            choices.intersection_update(c.eligible)
        if not choices:
            # Drop redundant cuts to give an inclusion-minimal conflicting family.
            core = exemplars[c.visible]
            for witness in core.copy():
                if not set(spec["readable"]).intersection(
                    *(w.eligible for w in core if w is not witness)
                ):
                    core.remove(witness)
            return {
                "conflict": {
                    "visible": dict(zip(slots, c.visible, strict=True)),
                    "cuts": [evidence(slots, w) for w in core],
                    "blocking_barriers": [
                        i
                        for i in range(len(spec["barriers"]))
                        if any(w.excluded_by & (1 << i) for w in core)
                    ],
                }
            }
    return {
        "crashes": count,
        "decoder": [
            {"visible": dict(zip(slots, state, strict=True)), "read": min(choices)}
            for state, choices in sorted(possible.items())
        ],
    }


def synthesize(spec):
    """Best-first search. Any valid extension must exclude at least one conflicting cut."""
    worlds = list(crashes(spec))
    barriers = spec["barriers"]
    all_selected = (1 << len(barriers)) - 1
    strongest = analyze(spec, worlds, all_selected)
    if "conflict" in strongest:
        return {"status": "impossible", "even_with_all": strongest["conflict"]}

    pending = [(0, 0, ())]
    seen = {0}
    tested = 0
    while pending:
        cost, size, chosen = heappop(pending)
        selected = sum(1 << i for i in chosen)
        tested += 1
        report = analyze(spec, worlds, selected)
        if "decoder" in report:
            return {
                "status": "safe",
                "selected": list(chosen),
                "cost": cost,
                "plans_examined": tested,
                **report,
                "drop_tests": [
                    {
                        "without": i,
                        "conflict": analyze(spec, worlds, selected ^ (1 << i))[
                            "conflict"
                        ],
                    }
                    for i in chosen
                ],
            }
        for i in report["conflict"]["blocking_barriers"]:
            new = selected | (1 << i)
            if new not in seen:
                seen.add(new)
                heappush(
                    pending,
                    (cost + barriers[i]["cost"], size + 1, tuple(sorted((*chosen, i)))),
                )
    raise AssertionError("strongest plan was feasible")


def portfolio(spec):
    """Characterize every safe plan at once, including irreplaceable flushes."""
    validate(spec)
    barriers = spec["barriers"]
    n = len(barriers)
    count = 1 << n
    universe = (1 << count) - 1
    # Bit p represents plan p. A crash survives exactly when p contains
    # none of the barriers in its exclusion mask.
    # Repeating blocks of 2**i ones followed by 2**i zeros, low bits
    # first. Divide the all-ones word by (2**block + 1) to form each mask.
    absent = [universe // ((1 << (1 << i)) + 1) for i in range(n)]
    survivors = {0: universe}
    invalid = {}
    for crash in crashes(spec):
        mask = crash.excluded_by
        if mask not in survivors:
            allowed = universe
            for i, without in enumerate(absent):
                if mask >> i & 1:
                    allowed &= without
            survivors[mask] = allowed
        bucket = invalid.setdefault(crash.visible, dict.fromkeys(spec["readable"], 0))
        for slot in bucket:
            if slot not in crash.eligible:
                bucket[slot] |= survivors[mask]

    feasible = universe
    for bucket in invalid.values():
        # For this observation, discard only plans ruling out every read.
        blocked = universe
        for forbidden in bucket.values():
            blocked &= forbidden
        feasible &= ~blocked
    # Shift safe plans without i to their supersets with i. Monotonicity
    # makes the union of these images exactly the nonminimal safe plans.
    basis = feasible
    for i, without in enumerate(absent):
        basis &= ~((feasible & without) << (1 << i))
    minimal = []
    while basis:
        bit = basis & -basis
        basis ^= bit
        p = bit.bit_length() - 1
        ids = [i for i in range(n) if p >> i & 1]
        minimal.append((sum(barriers[i]["cost"] for i in ids), len(ids), ids))
    minimal.sort()
    return {
        "total_plans": count,
        "safe_plans": feasible.bit_count(),
        "mandatory": [i for i in range(n) if feasible and not feasible & absent[i]],
        "minimum_cost": minimal[0][0] if minimal else None,
        "alternatives": [{"cost": cost, "selected": ids} for cost, _, ids in minimal],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", help="JSON scenario or demo")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--all-plans",
        action="store_true",
        help="list every inclusion-minimal safe barrier set",
    )
    mode.add_argument(
        "--check",
        nargs="*",
        type=int,
        default=None,
        help="selected zero-based barrier indices",
    )
    args = p.parse_args()
    try:
        path = (
            Path(__file__).with_name("rotating.json")
            if args.file == "demo"
            else Path(args.file)
        )
        spec = json.loads(path.read_text(encoding="utf-8"))
        if args.all_plans:
            report = portfolio(spec)
        elif args.check is None:
            report = synthesize(spec)
        else:
            worlds = list(crashes(spec))
            if any(not 0 <= i < len(spec["barriers"]) for i in args.check):
                raise ValueError("unknown barrier index")
            report = analyze(spec, worlds, sum(1 << i for i in set(args.check)))
        print(json.dumps(report, indent=2))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
