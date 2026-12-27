"""Challenge calendar and clock optimizations outside the high-reuse and low-ambiguity cases."""

import json
from collections import Counter
from datetime import datetime, timedelta
from itertools import product

from compare import HERE, ROOT, analyze, calendars, fingerprint, joins, profile


def disjoint():
    panel = calendars()
    probes = []
    for i, p in enumerate(panel["probes"]):
        # Changing weekday removes overlap without changing series length.
        date = datetime.fromisoformat(p["start"]) + timedelta(days=i // 4)
        probes.append(p | {"start": date.isoformat()})
    return panel | {"probes": probes}


def paired_completions():
    data = json.loads((HERE / "observations.json").read_text())
    for spans in data["spans_ms"].values():
        ordered = sorted(spans, key=lambda r: r[1])
        for i in range(0, len(ordered) - 1, 2):
            yield next(joins({"pair": ordered[i : i + 2]}))


def intervals(spec):
    wake = spec["events"]["wake"][1]
    lo, hi = spec["join"]["wake_delay"]
    boxes = []
    for start, lane, small, big in spec["transit"]:
        birth = spec["events"][start][1]
        finish = spec["events"][lane][1]
        a, b = spec["clocks"][lane]
        boxes.append(
            (
                max(lo, wake - min(finish + b, birth + big)),
                wake - max(finish + a, birth + small),
            )
        )
    return *boxes, hi


def enumerate_cost(a, b, latest):
    """Try all nine timer policies, starting with no measurements."""
    points = [
        (x, y, (x <= y, y <= x))
        for x in range(a[0], a[1] + 1)
        for y in range(b[0], b[1] + 1)
        if min(x, y) <= latest
    ]
    prices = {0: 0, 2: 1, 1: 2}
    for _, u, v in sorted(
        (prices[u] + prices[v], u, v) for u, v in product(prices, repeat=2)
    ):
        assigned = {}
        for x, y, truth in points:
            signature = (x // u if u else None, y // v if v else None)
            if assigned.setdefault(signature, truth) != truth:
                break
        else:
            return len(points), prices[u] + prices[v]
    raise RuntimeError("exact probes failed")


def benchmark(rounds):
    from adjacent import timer_cost

    timings = {}
    panel = disjoint()

    def calendars_at(reuse):
        return [
            fingerprint(panel, ROOT / "tzprobe", tolerate_loss=loss, reuse=reuse)
            for loss in (False, True)
        ]

    zones, timings["tzprobe"] = profile(
        {"reuse": lambda: calendars_at(True), "separate": lambda: calendars_at(False)},
        rounds,
    )
    specs = list(paired_completions())
    reports, timings["full"] = profile(
        {
            "propagate": lambda: [analyze(s) for s in specs],
            "enumerate": lambda: [analyze(s, prune=False) for s in specs],
        },
        rounds,
    )
    boxes = [intervals(s) for s in specs]
    pairs, timings["cost_only"] = profile(
        {
            "adjacent": lambda: [timer_cost(*b) for b in boxes],
            "enumerate": lambda: [enumerate_cost(*b) for b in boxes],
        },
        rounds,
    )
    if pairs != [(r["assignments"], r["cost"]) for r in reports]:
        raise RuntimeError("projected prices differ from full planner")
    return {
        "answers": {
            "costs": dict(Counter(cost for _, cost in pairs)),
            "assignments": sum(n for n, _ in pairs),
            "invitations": [r["chosen"] for r in zones],
        },
        "timings": timings,
    }


if __name__ == "__main__":
    print(json.dumps(benchmark(12), indent=2))
