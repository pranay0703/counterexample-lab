"""Extract only timing aggregates from four immutable Lighthouse log fixtures."""

import argparse
import gzip
import hashlib
import json
import subprocess
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REVISION = "f4d6ae061d5d8110794ab450d1e9957be8b9edea"
DIGESTS = {
    "amp": "53f4bbbdca63ba8e1044deb5055efc4e8c5bfa13ae9a8e4b97803e1d36be7897",
    "cnn": "3ad0a9adc1ebfdaef76afec4889a068ce7b9d9bcffed9ab839d990cffe096fc2",
    "intercom-widget": "f289cb660b3fa58d538f50c4a25240ec7ea8501880047c8d73f1c1919b66aaf8",
    "video-embed": "91b9b058dc3bae016ec05d68c9bf554ccfc8047f6a108029892c28b2f80ba890",
}
HERE = Path(__file__).resolve().parent


def durations(events):
    pending = {}
    completed = []
    for event in events:
        method = event["method"]
        p = event["params"]
        if method == "Network.requestWillBeSent":
            pending[p["requestId"]] = (
                p["timestamp"],
                p["request"]["url"].startswith(("http:", "https:")),
            )
        elif method == "Network.loadingFailed":
            pending.pop(p["requestId"], None)
        elif method == "Network.loadingFinished" and p["requestId"] in pending:
            start, http = pending.pop(p["requestId"])
            if http and p["timestamp"] >= start:
                ms = (p["timestamp"] - start) * 1000
                completed.append(
                    (
                        p["timestamp"],
                        len(completed),
                        int(Decimal(ms).to_integral_value(rounding=ROUND_HALF_UP)),
                    )
                )
    return [v for _, _, v in sorted(completed)]


def aggregate(values):
    if not values or max(values) > 3000:
        raise ValueError("trace outside declared 0..3000 ms domain")
    buckets = [50, 100, 250, 500, 1000]
    rows = []
    for i in range(0, len(values), 16):
        prefix = values[: i + 16]
        rows.append(
            [
                len(prefix),
                sum(prefix),
                *[sum(v <= bound for v in prefix) for bound in buckets],
            ]
        )
    return {
        "maximum": 3000,
        "slow_above": 150,
        "buckets": buckets,
        "rows": rows,
        "observed_slow": sum(v > 150 for v in values),
    }


def derive(name, source):
    if source is None:
        url = f"https://raw.githubusercontent.com/GoogleChrome/lighthouse/{REVISION}/core/test/fixtures/artifacts/{name}/devtoolslog.json.gz"
        data = subprocess.check_output(
            ["curl", "-fsS", "--max-filesize", "2200000", url], timeout=45
        )
    else:
        data = (source / (name + ".gz")).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGESTS[name]:
        raise ValueError(f"unexpected bytes for {name}")
    entries = json.loads(gzip.decompress(data), parse_float=Decimal)
    return aggregate(durations(entries))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        help="local directory of NAME.gz inputs, default downloads pinned files with curl",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="replace derived JSON instead of checking it",
    )
    args = parser.parse_args()
    for name in DIGESTS:
        spec = derive(name, args.source)
        path = HERE / f"{name}.json"
        if args.write:
            path.write_text(json.dumps(spec, indent=2) + "\n")
        elif json.loads(path.read_text()) != spec:
            raise RuntimeError(f"aggregate changed in {name}")
        print(name, spec["rows"][-1][0], "HTTP durations")
