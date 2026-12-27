"""Project one USGS catalog day and construct a fixed family of replay workloads."""

import argparse
import csv
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = "https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=2025-01-01&endtime=2025-01-02&minmagnitude=2&orderby=time-asc"
DAY = datetime(2025, 1, 1, tzinfo=UTC)
WINDOW = 4 * 60 * 60


def project(raw, destination):
    with (
        raw.open(encoding="utf-8", newline="") as src,
        destination.open("w", encoding="utf-8", newline="") as dst,
    ):
        fields = ["net", "id", "time", "updated"]
        writer = csv.DictWriter(
            dst, fieldnames=fields, lineterminator="\n", extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(
            row for row in csv.DictReader(src) if row["type"] == "earthquake"
        )


def traces(source=HERE / "2025-01-01.csv", records=3):
    grouped = defaultdict(list)
    with source.open(encoding="utf-8", newline="") as fp:
        for row in csv.DictReader(fp):
            seconds = int((datetime.fromisoformat(row["time"]) - DAY).total_seconds())
            if not 0 <= seconds < 86400:
                raise ValueError("unexpected origin date")
            grouped[row["net"]].append(
                (datetime.fromisoformat(row["updated"]), row["id"], seconds)
            )
    active = {}
    for network, events in sorted(grouped.items()):
        if len(events) < records:
            continue
        actions = [
            [name, "data", origin, 1] for _, name, origin in sorted(events)[:records]
        ]
        # Hypothetical update consumer: close earlier complete windows on
        # the first delivery. The archived feed contains no watermark fields.
        actions.insert(
            1, [network + ":advance", "mark", actions[0][2] // WINDOW * WINDOW]
        )
        active[network] = actions
    return active


def cases():
    streams = traces()
    names = list(streams)
    for i in range(len(names)):
        trio = (names + names)[i : i + 3]
        yield (
            "-".join(trio),
            {
                "ends": list(range(WINDOW, 86401, WINDOW)),
                "producers": {k: streams[k] for k in trio},
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path, help="local USGS csv for " + SOURCE)
    p.add_argument("destination", type=Path)
    args = p.parse_args()
    project(args.raw, args.destination)
