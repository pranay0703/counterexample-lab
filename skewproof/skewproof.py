"""Search for synchronized retry failures and synthesize robust retry delays."""

import argparse
import json
from itertools import product
from pathlib import Path

DEMO = {
    "window": 4,
    "capacity": 1,
    "deadline": 18,
    "retry": [1, 1, 1, 1],
    "max_jobs": 4,
    "skew": 1,
    "max_delay": 4,
}


def simulate(policy, jobs, starts, delays):
    """One FIFO stream per client. Break simultaneous ties by stream index."""
    remaining = list(jobs)
    due = list(starts)
    misses = [0, 0]
    trace = []
    window = -1
    budget = 0
    previous_joint = None
    locked = False
    while active := [
        due[i] for i in range(2) if remaining[i] and due[i] <= policy["deadline"]
    ]:
        now = min(active)
        if now // policy["window"] != window:
            window = now // policy["window"]
            budget = policy["capacity"]
        events = ["-", "-"]
        for i in range(2):
            if not remaining[i] or due[i] != now:
                continue
            if budget:
                budget -= 1
                remaining[i] -= 1
                misses[i] = 0
                due[i] = now + 1
                events[i] = "ok"
            else:
                events[i] = "retry"
                if misses[i] == len(policy["retry"]):
                    due[i] = policy["deadline"] + 1
                    events[i] = "exhausted"
                else:
                    due[i] = now + policy["retry"][misses[i]] + delays[i]
                    misses[i] += 1
        if all(e in ("retry", "exhausted") for e in events):
            locked |= previous_joint == now
            previous_joint = (
                due[0] if due[0] == due[1] and "exhausted" not in events else None
            )
        else:
            previous_joint = None
        trace.append([now, *events])
    attempts = sum(a != "-" for _, *actions in trace for a in actions)
    return {
        "score": (
            sum(remaining),
            policy["deadline"] + 1
            if any(remaining)
            else (trace[-1][0] if trace else 0),
            attempts,
        ),
        "starts": starts,
        "delays": delays,
        "remaining": remaining,
        "locked": locked,
        "trace": trace,
    }


def solve(p):
    for key, low, high in [
        ("window", 1, 100),
        ("capacity", 1, 10),
        ("deadline", 1, 500),
        ("max_jobs", 1, 8),
        ("skew", 0, 5),
        ("max_delay", 0, 8),
    ]:
        if type(p[key]) is not int or not low <= p[key] <= high:
            raise ValueError(f"{key} must be an integer in {low}..{high}")
    if (
        not isinstance(p["retry"], list)
        or not 1 <= len(p["retry"]) <= 12
        or any(type(d) is not int or not 1 <= d <= 500 for d in p["retry"])
    ):
        raise ValueError("provide 1..12 retry intervals of 1..500 ticks")
    skews = list(product(range(p["skew"] + 1), repeat=2))
    workloads = sorted(
        product(range(1, p["max_jobs"] + 1), repeat=2), key=lambda j: (sum(j), j)
    )
    for jobs in workloads:
        for start in skews:
            bad = simulate(p, jobs, start, (0, 0))
            if not bad["locked"] or not bad["score"][0]:
                continue
            controls = [
                simulate(p, single, start, (0, 0))
                for single in [(jobs[0], 0), (0, jobs[1])]
            ]
            if all(c["score"][0] == 0 for c in controls):
                return optimize(p, jobs, skews, bad, controls)
    return {"failure": None, "workloads": len(workloads), "skews": len(skews)}


def optimize(p, jobs, skews, bad, controls):
    best = None
    scores = []
    guarantees = {}
    for delays in product(range(p["max_delay"] + 1), repeat=2):
        runs = [simulate(p, jobs, s, delays) for s in skews]
        worst = max(runs, key=lambda r: r["score"])
        if worst["score"][0] == 0:
            # A faster completion may have required more attempts. Give
            # each bound its own adversary to avoid hiding the load peak.
            load = max(runs, key=lambda r: r["score"][2])
            key = (worst["score"][1], load["score"][2])
            guarantees.setdefault(
                key,
                {
                    "delays": delays,
                    "finish_by": key[0],
                    "attempts_at_most": key[1],
                    "latest_starts": worst["starts"],
                    "busiest_starts": load["starts"],
                },
            )
        scores.append(
            {"delays": delays, "worst_score": worst["score"], "starts": worst["starts"]}
        )
        if best is None or worst["score"] < best["score"]:
            best = worst
    # In increasing latency order, retain only strict load improvements.
    frontier = []
    fewest = None
    for key in sorted(guarantees):
        if fewest is None or key[1] < fewest:
            frontier.append(guarantees[key])
            fewest = key[1]
    return {
        "jobs": jobs,
        "guarantees": frontier,
        "failure": bad,
        "isolated": controls,
        "best_worst_case": best,
        "robust": best["score"][0] == 0,
        "skews_per_policy": len(skews),
        "audit": scores,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", help="JSON file or demo")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                solve(
                    DEMO
                    if args.policy == "demo"
                    else json.loads(Path(args.policy).read_text())
                ),
                indent=2,
            )
        )
    except (OSError, TypeError, ValueError, KeyError) as exc:
        parser.error(str(exc))
