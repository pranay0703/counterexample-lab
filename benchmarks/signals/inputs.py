"""Deterministic projections of a NOAA station export and CPython stack traces."""

import csv
import hashlib
import io
import json
import sys
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = (
    "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?"
    "begin_date=20250101&end_date=20250101&station=8518750&product=water_level"
    "&datum=MLLW&time_zone=gmt&units=metric&format=csv&application=counterexample_lab"
)
DIGEST = "ff88f2af849b86810f1860571740c34ee1b794df873b6ab6c8d0e3e467a9acd6"


def readings():
    data = (HERE / "battery.csv").read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("different NOAA export")
    reader = csv.reader(io.StringIO(data.decode("ascii"), newline=""))
    next(reader)
    heights = []
    for i, row in enumerate(reader):
        expected = datetime(2025, 1, 1) + timedelta(minutes=6 * i)
        value = 1000 * Decimal(row[1])
        if (
            len(row) != 8
            or row[0] != expected.strftime("%Y-%m-%d %H:%M")
            or row[3:] != ["0", "0", "0", "0", "v"]
            or not value.is_finite()
            or int(value) != value
        ):
            raise ValueError(f"invalid station observation at row {i + 2}")
        heights.append(int(value))
    if len(heights) != 240:
        raise ValueError("incomplete day")
    return heights


def water_windows():
    # Score every withheld time between the first and last samples of each block.
    series = readings()
    for offset in range(0, 240, 60):
        values = series[offset : offset + 60]
        anchors = [*range(0, 60, 10), 59]
        if any(abs(x - y) > 80 for x, y in zip(values, values[1:], strict=False)):
            raise ValueError("held-out series exceeds chosen slope")
        yield (
            {
                "samples": [[i, values[i]] for i in anchors],
                "slope": 80,
                "levels": [[z, 1] for z in range(0, 2000, 125)],
                "candidates": [i for i in range(60) if i not in anchors],
            },
            values,
        )


def low_water():
    # Quantize to 150 mm after shifting the zero down one bin.
    bins = [(v + 150) // 150 for v in readings()]
    for offset in range(0, 240, 12):
        values = bins[offset : offset + 12]
        if not all(0 <= v <= 14 for v in values) or any(
            abs(x - y) > 1 for x, y in zip(values, values[1:], strict=False)
        ):
            raise ValueError("held-out series outside discrete model")
        yield (
            {
                "ticks": 12,
                "ceiling": 14,
                "max_change": 1,
                "offline_at_most": 4,
                "means": [
                    [i, i + 6, (sum(values[i : i + 6]) + 3) // 6] for i in (0, 3, 6)
                ],
            },
            values,
        )


def sheets():
    data = (HERE / "battery.csv").read_bytes()
    # An unlabeled numeric export with fixed three-place precision can
    # admit both decimal-point and thousands-grouping interpretations.
    raw = list(csv.reader(io.StringIO(data.decode("ascii"))))[1:]
    reduced = "".join(
        f"{Decimal(r[1]):.3f};{Decimal(r[2]):.3f}\n" for r in raw
    ).encode()
    for payload, delimiter, columns in ((data, ",", (1, 2)), (reduced, ";", (0, 1))):
        yield (
            payload,
            {
                "pipelines": [
                    {
                        "encoding": enc,
                        "decimal": dec,
                        "header": hdr,
                        "column": col,
                        "delimiter": delimiter,
                    }
                    for col in columns
                    for hdr in (True, False)
                    for enc in ("utf-8", "latin-1")
                    for dec in (".", ",")
                ],
                "questions": [
                    {"field": f, "cost": c}
                    for f, c in (
                        ("column", 4),
                        ("header", 1),
                        ("decimal", 3),
                        ("encoding", 1),
                    )
                ]
                + [
                    {"record": i, "cost": 2}
                    for i in (1, 2, 11, 21, 41, 61, 81, 121, 161, 201, 221, 241)
                ],
            },
        )


def trace(operation, stride):
    events = []
    stack = []

    def hook(frame, event, _):
        module = frame.f_globals.get("__name__", "")
        if module == "json" or module.startswith("json."):
            if event == "call":
                stack.append(frame.f_code.co_qualname)
            elif event == "return":
                stack.pop()
            if stack and event in {"call", "return", "line"}:
                events.append((event, list(stack)))
        return hook

    previous = sys.gettrace()
    sys.settrace(hook)
    try:
        operation()
    finally:
        sys.settrace(previous)
    return [
        s for i, (kind, s) in enumerate(events) if kind != "line" or i % stride == 0
    ]


def capture():
    data = (ROOT / "scrapetwins/lighthouse/cnn.json").read_bytes()
    text = data.decode()
    obj = json.loads(data)
    return {
        "read_bytes": trace(lambda: json.loads(data), 3),
        "read_text": trace(lambda: json.loads(text), 3),
        "write": trace(lambda: json.dumps(obj), 3),
        "write_sorted": trace(lambda: json.dumps(obj, sort_keys=True), 8),
    }


def profiles():
    traces = json.loads((HERE / "profiles.json").read_text())
    for name, stacks in traces.items():
        calls = {s[-1]: set() for s in stacks}
        counts = Counter(stacks[0])
        for a, b in zip(stacks, stacks[1:], strict=False):
            if len(b) > len(a):
                calls[a[-1]].add(b[-1])
                counts[b[-1]] += 1
            if a != b and a != b[:-1] and b != a[:-1]:
                raise ValueError("impossible trace transition")
        spec = {
            "ticks": len(stacks),
            "period": 3,
            "root": stacks[0][0],
            "samples": stacks[::3],
            "entries": dict(counts),
            "calls": {k: sorted(v) for k, v in calls.items()},
            "available": [
                t for t in range(len(stacks)) if t % 3 and t < len(stacks) - 1
            ],
        }
        yield name, spec, tuple(map(tuple, stacks))


if __name__ == "__main__":
    print(json.dumps(capture(), indent=2))
