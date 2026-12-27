"""The Last Connection. Choose a journey under correlated, partially observed delays."""

import argparse
import json
from functools import cache
from itertools import combinations
from math import inf
from pathlib import Path

from timetable import Timetable


def observation(stop, t, view):
    reports, board = view
    return {
        "stop": stop,
        "time": t,
        "reports": list(map(list, reports)),
        "departures": list(map(list, board)),
    }


def replay(table, policy):
    """Travel independently in each world using only observable policy branches."""
    results = {}
    for name in table.worlds:
        stop, t = table.origin, table.start
        trace = []
        nodes = policy
        while stop != table.destination:
            view = observation(stop, t, table.observe(name, stop, t))
            # JSON true and false must never stand in for integer clock ticks.
            expected = json.dumps(view, sort_keys=True)
            matches = [
                node
                for node in nodes
                if json.dumps(node["when"], sort_keys=True, allow_nan=False) == expected
            ]
            if len(matches) != 1:
                raise ValueError(
                    f"{name}: missing or ambiguous instruction at {stop}, {t}"
                )
            node = matches[0]
            service = node["board"]
            if service is not None and service not in table.board.get(
                (name, stop, t), {}
            ):
                raise ValueError(f"{name}: service not available")
            trace.append([stop, t, service])
            step = table.advance((name,), stop, t, service)
            if not step:
                raise ValueError(f"{name}: waited past last departure")
            stop, t, _ = step[0]
            nodes = node["next"]
        results[name] = {
            "arrival": t,
            "regret": t - table.clairvoyant(name)["arrival"],
            "decisions": trace,
        }
    return results


def plan(table):
    names = tuple(table.worlds)
    origin = (table.origin, table.start)
    best = {name: table.clairvoyant(name) for name in names}
    unreachable = [name for name in names if best[name] is None]
    if unreachable:
        return {
            "status": "unreachable",
            "clairvoyant": best,
            "unreachable": unreachable,
        }
    choices = {}

    @cache
    def value(group, stop, t):
        if stop == table.destination:
            return max(t - best[name]["arrival"] for name in group)
        # Keep suspended generator frames off the call stack for long waits.
        worst = 0
        for _, pool in table.split(group, stop, t):
            worst = max(worst, decide(pool, stop, t))
        return worst

    @cache
    def decide(pool, stop, t):
        # Everyone in this information set must take the same action.
        worst = inf
        board = table.board.get((pool[0], stop, t), {})
        for action in [*sorted(board), None]:
            outcomes = table.advance(pool, stop, t, action)
            if not outcomes:
                continue
            cost = 0
            for at, time, following in outcomes:
                cost = max(cost, value(following, at, time))
            if cost < worst:
                worst = cost
                choices[pool, stop, t] = action
        return worst

    def emit(group, stop, t):
        if stop == table.destination:
            return []
        rows = []
        for view, pool in table.split(group, stop, t):
            action = choices[pool, stop, t]
            then = []
            for at, time, following in table.advance(pool, stop, t, action):
                then.extend(emit(following, at, time))
            rows.append(
                {"when": observation(stop, t, view), "board": action, "next": then}
            )
        return rows

    optimum = value(names, *origin)
    core = next(
        sub
        for k in range(1, len(names) + 1)
        for sub in combinations(names, k)
        if value(sub, *origin) == optimum
    )
    result = {"clairvoyant": best, "minimum_scenarios": list(core)}
    if optimum == inf:
        return {**result, "status": "no_common_policy", "worst_regret": None}
    policy = emit(names, *origin)
    journeys = replay(table, policy)
    if max(row["regret"] for row in journeys.values()) != optimum:
        raise RuntimeError("policy disagrees with computed value")
    return {
        **result,
        "status": "optimal",
        "worst_regret": optimum,
        "policy": policy,
        "replay": journeys,
    }


def delay_limit(data):
    """Find the first common bulletin lag that worsens optimal regret."""
    initial = Timetable(data)
    baseline = plan(initial)
    if baseline["status"] != "optimal":
        return {"status": baseline["status"]}
    result = {"status": "optimal", "initial_regret": baseline["worst_regret"]}
    # A board action is possible only on departure ticks. Reports seen
    # between departures persist until the next useful decision. Advancing
    # lag cannot help because observations retain original issue timestamps.
    departures = {t for times in initial.times.values() for t in times}
    sent = {t for world in initial.worlds.values() for t, _ in world.news}
    changes = sorted({d - s + 1 for d in departures for s in sent if s <= d})
    low, high = 0, len(changes)
    first_loss = None
    while low < high:
        mid = (low + high) // 2
        plan_at_lag = plan(Timetable(data, report_delay=changes[mid]))
        if (
            plan_at_lag["status"] == "optimal"
            and plan_at_lag["worst_regret"] == result["initial_regret"]
        ):
            low = mid + 1
        else:
            high = mid
            first_loss = plan_at_lag
    if first_loss is None:
        return {**result, "first_loss": None}
    return {
        **result,
        "first_loss": {
            "delay": changes[low],
            "status": first_loss["status"],
            "worst_regret": first_loss["worst_regret"],
            "minimum_scenarios": first_loss["minimum_scenarios"],
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="JSON file or demo")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--delay-limit",
        action="store_true",
        help="find the first common announcement delay that hurts the plan",
    )
    mode.add_argument(
        "--replay", type=Path, help="execute the policy in a saved JSON result"
    )
    args = parser.parse_args()
    try:
        path = (
            Path(__file__).with_name("departure.json")
            if args.source == "demo"
            else Path(args.source)
        )
        data = json.loads(path.read_text())
        if args.delay_limit:
            result = delay_limit(data)
        elif args.replay:
            result = replay(
                Timetable(data), json.loads(args.replay.read_text())["policy"]
            )
        else:
            result = plan(Timetable(data))
        print(json.dumps(result, indent=2))
    except (OSError, TypeError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
