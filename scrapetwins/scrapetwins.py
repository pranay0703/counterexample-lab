"""Find SLO counterexamples and exact instrumentation budgets in small scrape models."""

import argparse
import json
import sys
from dataclasses import asdict
from itertools import product
from pathlib import Path

if __package__:
    from .blocks import Blocks
else:
    from blocks import Blocks

DEMO = {
    "ticks": 4,
    "latencies": [1, 2, 3, 6],
    "reset_before": [3],
    "scrapes": [4],
    "buckets": [5],
    "extra_scrapes": [1, 2, 3],
    "extra_buckets": [2],
    "slow_above": 2,
    "max_slow": 0,
}


def validate(spec, engine="blocks"):
    if not isinstance(spec, dict) or set(spec) != set(DEMO):
        raise ValueError(f"expected exactly these fields: {', '.join(DEMO)}")
    n = spec["ticks"]
    if engine not in ("blocks", "exhaustive"):
        raise ValueError("unknown search engine")
    bound = 64 if engine == "blocks" else 12
    if type(n) is not int or not 1 <= n <= bound:
        raise ValueError(f"ticks must be an integer in 1..{bound}")
    for key in (
        "latencies",
        "reset_before",
        "scrapes",
        "buckets",
        "extra_scrapes",
        "extra_buckets",
    ):
        items = spec[key]
        high = n if key in ("reset_before", "scrapes", "extra_scrapes") else 10**9
        if (
            not isinstance(items, list)
            or len(items) > 16
            or any(type(x) is not int or not 1 <= x <= high for x in items)
            or len(set(items)) != len(items)
        ):
            raise ValueError(f"{key} needs up to 16 unique integers in 1..{high}")
    if not spec["latencies"] or not spec["scrapes"]:
        raise ValueError("latencies and scrapes cannot be empty")
    for key in ("scrapes", "buckets"):
        if set(spec[key]) & set(spec["extra_" + key]):
            raise ValueError(f"extra_{key} must be disjoint from {key}")
    for key in ("slow_above", "max_slow"):
        if type(spec[key]) is not int or spec[key] < 0:
            raise ValueError(f"{key} must be a nonnegative integer")
    options = len(spec["extra_buckets"]) + len(spec["extra_scrapes"])
    histories = (len(spec["latencies"]) + 1) ** n
    if options > 10:
        raise ValueError("expected at most ten optional instruments")
    if engine == "exhaustive" and (
        histories > 30000 or histories * 2**options > 1_000_000
    ):
        raise ValueError(
            "search exceeds 10 options, 30000 histories or 1000000 history/plan evaluations"
        )


def record(history, resets, scrapes, buckets):
    """Rows contain count, sum and one cumulative count per finite upper bound."""
    count = total = 0
    bins = [0] * len(buckets)
    rows = []
    for tick, latency in enumerate(history, 1):
        if tick in resets:
            count = total = 0
            bins = [0] * len(buckets)
        if latency:
            count += 1
            total += latency
            for i, upper in enumerate(buckets):
                bins[i] += latency <= upper
        if tick in scrapes:
            rows.append((count, total, *bins))
    return tuple(rows)


def collision(histories, resets, scrapes, buckets, *, minimize=False):
    # One least-populated representative per verdict per equivalence class
    # suffices to minimize the number of requests across both histories.
    seen = {}
    best = None
    for history, bad, size in histories:
        rows = record(history, resets, scrapes, buckets)
        pair = seen.setdefault(rows, [None, None])
        if pair[bad] is None or pair[bad] > (size, history):
            pair[bad] = (size, history)
        if pair[0] is not None and pair[1] is not None:
            key = (pair[0][0] + pair[1][0], pair[0][1], pair[1][1], rows)
            if best is None or key < best:
                best = key
            if not minimize:
                break
    if best is None:
        return None
    size, good, bad, rows = best
    return {
        "requests": size,
        "pass": list(good),
        "fail": list(bad),
        "shared_rows": [list(row) for row in rows],
    }


def subsets(items):
    for mask in range(1 << len(items)):
        yield [x for i, x in enumerate(items) if mask & (1 << i)]


def reference_search(spec):
    alphabet = [0, *sorted(spec["latencies"])]
    histories = [
        (
            h,
            sum(x > spec["slow_above"] for x in h) > spec["max_slow"],
            sum(x != 0 for x in h),
        )
        for h in product(alphabet, repeat=spec["ticks"])
    ]
    resets = set(spec["reset_before"])

    def search(times, bounds, *, minimize=False):
        return collision(histories, resets, times, bounds, minimize=minimize)

    return search


def block_search(model):
    def search(times, bounds, *, minimize=False):
        pair = model.find(times, bounds)
        if pair is None:
            return None
        size, good, bad = pair
        rows = record(good, model.resets, times, bounds)
        if (
            rows != record(bad, model.resets, times, bounds)
            or sum(x > model.slow for x in good) > model.limit
            or sum(x > model.slow for x in bad) <= model.limit
        ):
            raise RuntimeError("compressed witness failed replay")
        return {
            "requests": size,
            "pass": list(good),
            "fail": list(bad),
            "shared_rows": [list(row) for row in rows],
        }

    return search


def schedules(spec, optimized):
    """Every observable reset epoch must be sampled at its last tick."""
    times = sorted(spec["extra_scrapes"])
    if not optimized:
        yield from subsets(times)
        return
    # Constant verdicts need no extra readings. Otherwise an unseen tick
    # can carry request k+1, flipping the verdict with every other tick fixed.
    if (
        spec["max_slow"] >= spec["ticks"]
        or max(spec["latencies"]) <= spec["slow_above"]
    ):
        yield []
        return
    required = {spec["ticks"], *(t - 1 for t in spec["reset_before"] if t > 1)} - set(
        spec["scrapes"]
    )
    if required.issubset(times):
        for optional in subsets([t for t in times if t not in required]):
            yield sorted([*required, *optional])


def analyze(spec, *, engine="blocks", stats=False):
    validate(spec, engine)
    model = Blocks(spec) if engine == "blocks" else None
    search = block_search(model) if model else reference_search(spec)
    scrapes, buckets = sorted(spec["scrapes"]), sorted(spec["buckets"])
    witness = search(scrapes, buckets, minimize=True)
    # An indistinguishable pair under every probe also defeats every subset.
    all_times = sorted(scrapes + spec["extra_scrapes"])
    all_bins = sorted(buckets + spec["extra_buckets"])
    impossible = search(all_times, all_bins, minimize=True) if witness else None
    frontier = {}
    tried = 0
    if not impossible:
        for times in schedules(spec, model is not None):
            for bins in subsets(sorted(spec["extra_buckets"])):
                when = sorted(scrapes + times)
                bounds = sorted(buckets + bins)
                # Count and sum are always exported. Count also serves as +Inf.
                counters = 2 + len(bounds)
                cost = (counters, counters * len(when))
                if any(a <= cost[0] and b <= cost[1] for a, b in frontier):
                    continue
                tried += 1
                if witness and search(when, bounds):
                    continue
                frontier = {
                    (a, b): p
                    for (a, b), p in frontier.items()
                    if a < cost[0] or b < cost[1]
                }
                frontier[cost] = {
                    "scrapes": when,
                    "buckets": bounds,
                    "counters": counters,
                    "values_read": cost[1],
                }
    # Each optional instrument on a frontier plan must be indispensable.
    # Show the two histories that would collide if it were removed.
    for plan in frontier.values():
        plan["drop_tests"] = []
        for key in ("scrapes", "buckets"):
            for item in plan[key]:
                if item in spec[key]:
                    continue
                reduced = dict(plan)
                reduced[key] = [x for x in plan[key] if x != item]
                twin = search(
                    reduced["scrapes"],
                    reduced["buckets"],
                    minimize=True,
                )
                plan["drop_tests"].append(
                    {"remove_from": key, "value": item, "witness": twin}
                )
    result = {
        "histories": (1 + len(spec["latencies"])) ** spec["ticks"],
        "base": {"scrapes": scrapes, "buckets": buckets, "witness": witness},
        "frontier": [frontier[c] for c in sorted(frontier)],
        "impossible_even_with_all": {
            "scrapes": all_times,
            "buckets": all_bins,
            "witness": impossible,
        }
        if impossible
        else None,
    }

    if stats:
        result["stats"] = {
            "engine": engine,
            "plans_checked": tried,
            **(asdict(model.work) if model else {"materialized": result["histories"]}),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", help="JSON file, '-' for stdin, or 'demo'")
    parser.add_argument("--engine", choices=["blocks", "exhaustive"], default="blocks")
    parser.add_argument(
        "--stats", action="store_true", help="report engine-specific work counters"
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
        print(json.dumps(analyze(spec, engine=args.engine, stats=args.stats), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
