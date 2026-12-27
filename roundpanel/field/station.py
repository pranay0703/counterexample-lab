"""Extract annual vectors from the public NOAA monthly file, in calendar order."""

import csv
import hashlib
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
YEARS = range(1990, 2022)
DATA = HERE / "mauna_loa.csv"
DIGEST = "63444cee4b958598a69212b529960178f8101e99defedca2cdf57c7343dc4a33"


def extract(file):
    values = {}
    with file.open(encoding="utf-8-sig") as fp:
        for row in csv.DictReader(line for line in fp if not line.startswith("#")):
            y = int(row["year"])
            if y not in YEARS:
                continue
            key = date(y, int(row["month"]), 1)
            try:
                deviation = Decimal(row["sdev"])
                value = Decimal(row["average"])
            except InvalidOperation as exc:
                raise ValueError(f"invalid decimal: {key}") from exc
            if (
                key in values
                or int(row["ndays"]) <= 0
                or not deviation.is_finite()
                or deviation < 0
            ):
                raise ValueError(f"duplicate or interpolated month: {key}")
            if not value.is_finite() or value <= 0:
                raise ValueError(f"invalid mean: {key}")
            values[key] = value
    expected = [date(y, m, 1) for y in YEARS for m in range(1, 13)]
    if sorted(values) != expected:
        raise ValueError("expected all 384 months")
    header = "year," + ",".join(f"m{m:02d}" for m in range(1, 13))
    lines = [
        str(y) + "," + ",".join(str(values[date(y, m, 1)]) for m in range(1, 13))
        for y in YEARS
    ]
    return ("\n".join([header, *lines]) + "\n").encode("ascii")


def read():
    raw = DATA.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("stored fixture was changed")
    return [
        list(map(float, row[1:]))
        for row in list(csv.reader(raw.decode("ascii").splitlines()))[1:]
    ]


if __name__ == "__main__":
    rows = extract(Path(sys.argv[1]))
    if hashlib.sha256(rows).hexdigest() != DIGEST:
        raise SystemExit("selected monthly data differ from the pinned version")
    sys.stdout.buffer.write(rows)
