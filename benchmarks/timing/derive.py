"""Verify small, reproducible projections of BTS and Lighthouse source data."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scrapetwins"))
from lighthouse.derive import DIGESTS, REVISION  # noqa:E402

NYC = "https://files.pythonhosted.org/packages/a1/6a/ce6fe2de399a54e1fc4c4b60c61987854974b936bab6d0f6444bc76939db/nycflights13-0.0.3.tar.gz"
SHA = "d9ef2f5cf1bebca7e30b4daf69dcd7a8fd71f25b7196f5dc489879ad7e3e8a37"


def fetch(base, name, url, digest):
    data = (
        (base / name).read_bytes()
        if base
        else subprocess.check_output(
            ["curl", "-fsSL", "--max-filesize", "9000000", url], timeout=60
        )
    )
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"unexpected source bytes for {name}")
    return data


def project(events):
    inflight = {}
    spans = []
    for event in events:
        p = event["params"]
        if event["method"] == "Network.requestWillBeSent":
            inflight[p["requestId"]] = (
                p["timestamp"],
                p["request"]["url"].startswith(("https:", "http:")),
            )
        elif event["method"] == "Network.loadingFailed":
            inflight.pop(p["requestId"], None)
        elif (
            event["method"] == "Network.loadingFinished" and p["requestId"] in inflight
        ):
            start, http = inflight.pop(p["requestId"])
            if http and p["timestamp"] >= start:
                spans.append((start, p["timestamp"]))
    origin = min(spans)[0]
    return [
        [
            int(Decimal((t - origin) * 1000).to_integral_value(rounding=ROUND_HALF_UP))
            for t in span
        ]
        for span in sorted(spans)
    ]


def minutes(hhmm):
    h, m = divmod(int(hhmm), 100)
    return 60 * h + m


def flights(raw):
    days = defaultdict(dict)
    for row in csv.DictReader(raw):
        day = int(row["day"])
        if (
            (row["origin"], row["month"], row["dest"]) != ("JFK", "1", "LAX")
            or day > 28
            or row["arr_delay"] in ("NA", "")
        ):
            continue
        depart = minutes(row["sched_dep_time"])
        if depart >= 12 * 60:
            continue
        arrival = minutes(row["sched_arr_time"]) + 180 + int(row["arr_delay"])
        if arrival <= depart:
            raise ValueError("invalid arrival")
        key = (row["carrier"] + row["flight"], depart)
        if key in days[day]:
            raise ValueError("duplicate scheduled flight")
        days[day][key] = arrival
    panels = []
    for start in range(1, 29, 7):
        group = [days[i] for i in range(start, start + 7)]
        common = set.intersection(*map(set, group))
        panels.append(
            {
                "jan_start": start,
                "flights": [
                    [code, d, *[g[code, d] for g in group]]
                    for code, d in sorted(common, key=lambda r: (r[1], r[0]))
                ],
            }
        )
    return panels


def derive(base):
    data = fetch(base, "nyc.tgz", NYC, SHA)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        inner = archive.extractfile(
            "nycflights13-0.0.3/nycflights13/data/flights.csv.zip"
        )
        with (
            zipfile.ZipFile(io.BytesIO(inner.read())) as z,
            z.open("flights.csv") as raw,
        ):
            panels = flights(io.TextIOWrapper(raw, encoding="utf-8"))
    traces = {}
    for name, digest in DIGESTS.items():
        url = f"https://raw.githubusercontent.com/GoogleChrome/lighthouse/{REVISION}/core/test/fixtures/artifacts/{name}/devtoolslog.json.gz"
        payload = fetch(base, name + ".gz", url, digest)
        traces[name] = project(
            json.loads(gzip.decompress(payload), parse_float=Decimal)
        )
    return {"january": panels, "spans_ms": traces}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    result = derive(args.source)
    dest = HERE / "observations.json"
    if args.write:
        dest.write_text(json.dumps(result) + "\n")
    elif result != json.loads(dest.read_text()):
        raise SystemExit("projection mismatch")
    print("Flight and network projections agree with the source files.")
