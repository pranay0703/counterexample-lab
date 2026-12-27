"""Replay fixed release times under a bounded pair of FIFO rate-limited clients."""

import argparse
import json
from itertools import product
from pathlib import Path


def validate(case):
    queues = case["arrivals"]
    if not isinstance(queues, list) or len(queues) != 2:
        raise ValueError("expected two FIFO streams")
    for stream in queues:
        if (
            not isinstance(stream, list)
            or not 1 <= len(stream) <= 256
            or any(type(t) is not int or not 0 <= t <= 1000000 for t in stream)
            or stream != sorted(stream)
        ):
            raise ValueError("expected 1..256 ordered release times per client")
    if (
        not isinstance(case["retry"], list)
        or not 1 <= len(case["retry"]) <= 12
        or any(type(t) is not int or not 1 <= t <= 10000 for t in case["retry"])
    ):
        raise ValueError("expected 1..12 positive retry intervals up to 10,000 ticks")
    for k, lo, hi in [
        ("deadline", 1, 1000000),
        ("window", 1, 10000),
        ("capacity", 1, 256),
        ("skew", 0, 5),
        ("max_delay", 0, 8),
    ]:
        if type(case[k]) is not int or not lo <= case[k] <= hi:
            raise ValueError(f"{k} outside {lo}..{hi}")


def simulate(case, start, delay):
    """Race two next-ready times. A failed job halts its stream."""
    queues = case["arrivals"]
    due = [q[0] + start[i] for i, q in enumerate(queues)]
    sent = [0, 0]
    failures = [0, 0]
    limit = case["deadline"]
    retry = case["retry"]
    width = case["window"]
    window = -1
    attempts = 0
    last = 0
    while True:
        i = int(due[1] < due[0])
        now = due[i]
        if now > limit:
            break
        last = now
        attempts += 1
        if now // width != window:
            window = now // width
            tokens = case["capacity"]
        if tokens:
            tokens -= 1
            sent[i] += 1
            failures[i] = 0
            if sent[i] == len(queues[i]):
                due[i] = limit + 1
            else:
                due[i] = max(now + 1, queues[i][sent[i]] + start[i])
        elif failures[i] == len(retry):
            due[i] = limit + 1
        else:
            due[i] = now + retry[failures[i]] + delay[i]
            failures[i] += 1
    remaining = len(queues[0]) + len(queues[1]) - sum(sent)
    return remaining, limit + 1 if remaining else last, attempts


def optimize(case):
    validate(case)
    starts = tuple(product(range(case["skew"] + 1), repeat=2))
    audit = []
    for delay in product(range(case["max_delay"] + 1), repeat=2):
        scores = [simulate(case, s, delay) for s in starts]
        worst = max(scores)
        audit.append(
            {"delay": delay, "score": worst, "starts": starts[scores.index(worst)]}
        )
    return {"best": min(audit, key=lambda r: r["score"]), "audit": audit}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    try:
        print(
            json.dumps(
                optimize(json.loads(parser.parse_args().file.read_text())), indent=2
            )
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
