"""Cross-check four inference tasks on immutable local observations."""

import argparse
import heapq
import json
import platform
import sys
from datetime import datetime, timedelta
from itertools import product
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [
    str(ROOT / p) for p in ("connections", "tzprobe", "join_timing", "skewproof")
]
from arrivals import optimize  # noqa:E402
from timetable import Timetable  # noqa:E402

from connections import plan  # noqa:E402
from join_timing import analyze  # noqa:E402
from tzprobe import fingerprint  # noqa:E402


def boards(weeks):
    for week in weeks:
        worlds = {
            f"jan-{week['jan_start'] + day:02d}": {
                "trips": [
                    [s, "JFK", "LAX", d, arrivals[day]]
                    for s, d, *arrivals in week["flights"]
                ]
            }
            for day in range(7)
        }
        for hour in range(7, 11):
            yield Timetable(
                {"from": "JFK", "to": "LAX", "worlds": worlds, "start": 60 * hour}
            )


def calendars():
    panel = json.loads((ROOT / "tzprobe/panel.json").read_text())
    return {
        **panel,
        "probes": [
            p
            | {
                "start": (
                    datetime.fromisoformat(p["start"]) - timedelta(weeks=j)
                ).isoformat(),
                "weeks": 52,
            }
            for j in range(4)
            for p in panel["probes"]
        ],
    }


def joins(spans):
    for requests in spans.values():
        for offset in range(0, len(requests), 32):
            block = requests[offset : offset + 32]
            end = max(t for _, t in block)
            events = {"wake": ["front", end + 1]}
            transit = []
            replies = {}
            probes = []
            for i, name in enumerate(("left", "right")):
                start, finish = max(block[i::2], key=lambda span: span[1])
                events[name] = [name, finish]
                events[name + "_start"] = ["front", start]
                floor = (finish - start) // 4 * 4
                transit.append([name + "_start", name, floor, floor + 3])
                replies[name] = 0
                probes.append(
                    {
                        "name": name + "_exact",
                        "from": name,
                        "to": "wake",
                        "width": 1,
                        "cost": 2,
                    }
                )
                probes.append(
                    {
                        "name": name + "_coarse",
                        "from": name,
                        "to": "wake",
                        "width": 2,
                        "cost": 1,
                    }
                )
            yield {
                "clocks": {"front": [0, 0], "left": [-12, 12], "right": [-12, 12]},
                "events": events,
                "transit": transit,
                "join": {"replies": replies, "resume": "wake", "wake_delay": [0, 3]},
                "probes": probes,
            }


def releases(spans):
    for requests in spans.values():
        for offset in range(0, len(requests), 256):
            block = requests[offset : offset + 256]
            arrivals = [
                [(start - block[0][0]) // 10 for start, _ in block[i::2]]
                for i in (0, 1)
            ]
            yield {
                "arrivals": arrivals,
                "window": 4,
                "capacity": 4,
                "deadline": max(map(max, arrivals)) + len(block) + 20,
                "retry": [1, 2, 4, 8],
                "max_delay": 3,
                "skew": 1,
            }


def priority_queue(case):
    """Independent event calendar with a separate lane per client."""
    arrivals = case["arrivals"]
    deadline = case["deadline"]

    def run(start, delay):
        queue = [(times[0] + start[i], i, 0, 0) for i, times in enumerate(arrivals)]
        heapq.heapify(queue)
        credits = {}
        left = sum(map(len, arrivals))
        attempts = last = 0
        while queue:
            t, i, j, step = heapq.heappop(queue)
            if t > deadline:
                break
            attempts += 1
            last = t
            window = t // case["window"]
            if credits.setdefault(window, case["capacity"]):
                credits[window] -= 1
                left -= 1
                if j + 1 < len(arrivals[i]):
                    ready = max(t + 1, arrivals[i][j + 1] + start[i])
                    heapq.heappush(queue, (ready, i, j + 1, 0))
            elif step < len(case["retry"]):
                retry = t + delay[i] + case["retry"][step]
                heapq.heappush(queue, (retry, i, j, step + 1))
        return left, deadline + 1 if left else last, attempts

    audit = []
    for d in product(range(case["max_delay"] + 1), repeat=2):
        starts = list(product(range(case["skew"] + 1), repeat=2))
        scores = {s: run(s, d) for s in starts}
        worst = max(starts, key=scores.get)
        audit.append({"delay": d, "score": scores[worst], "starts": worst})
    return {"best": min(audit, key=lambda row: row["score"]), "audit": audit}


def profile(variants, rounds):
    names = list(variants)
    samples = {name: [] for name in names}
    expected = None
    for trial in range(rounds + 1):
        for name in names[:: 1 if trial % 2 == 0 else -1]:
            start = perf_counter_ns()
            result = variants[name]()
            elapsed = perf_counter_ns() - start
            if expected is not None and expected != result:
                raise RuntimeError(f"full report differs for {name}")
            expected = result
            if trial:
                samples[name].append(elapsed)
    return expected, {
        "ns": samples,
        "median_ns": {k: median(v) for k, v in samples.items() if v},
    }


def benchmark(rounds):
    data = json.loads((HERE / "observations.json").read_text())
    flights = list(boards(data["january"]))
    panel = calendars()
    clock = list(joins(data["spans_ms"]))
    jobs = list(releases(data["spans_ms"]))
    timings = {}
    routes, timings["connections"] = profile(
        {
            "direct": lambda: [plan(t) for t in flights],
            "game": lambda: [plan(t, specialize=False) for t in flights],
        },
        rounds,
    )

    def calendar(reuse):
        return [
            fingerprint(panel, ROOT / "tzprobe", tolerate_loss=loss, reuse=reuse)
            for loss in (False, True)
        ]

    zones, timings["tzprobe"] = profile(
        {"reuse": lambda: calendar(True), "separate": lambda: calendar(False)}, rounds
    )
    outcomes, timings["join_timing"] = profile(
        {
            "propagate": lambda: [analyze(c) for c in clock],
            "enumerate": lambda: [analyze(c, prune=False) for c in clock],
        },
        rounds,
    )
    retries, timings["skewproof"] = profile(
        {
            "two_cursors": lambda: [optimize(c) for c in jobs],
            "heapq": lambda: [priority_queue(c) for c in jobs],
        },
        rounds,
    )
    return {
        "platform": [platform.system(), platform.machine(), platform.python_version()],
        "answers": {
            "regret_minutes": [r["worst_regret"] for r in routes],
            "invitations": [r["chosen"] for r in zones],
            "feasible_clocks": [r["assignments"] for r in outcomes],
            "join_costs": [r["cost"] for r in outcomes],
            "retry_policies": [r["best"] for r in retries],
            "unshifted_scores": [r["audit"][0]["score"] for r in retries],
        },
        "timings": timings,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rounds", type=int, choices=(0, 2, 8, 12, 20), default=12)
    args = p.parse_args()
    print(json.dumps(benchmark(args.rounds), indent=2))
