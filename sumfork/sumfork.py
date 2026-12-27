"""Ask the cheapest questions that determine a CSV total across candidate parsers."""

import argparse
import codecs
import csv
import io
import json
import re
import unicodedata
from decimal import Decimal, localcontext
from itertools import combinations
from pathlib import Path

DEFAULTS = {
    "encoding": "utf-8",
    "normalize": "none",
    "delimiter": ";",
    "header": False,
    "column": 0,
    "decimal": ".",
}
LIMIT = 1024 * 1024


def settings(overrides):
    if not isinstance(overrides, dict) or overrides.keys() - DEFAULTS.keys():
        raise ValueError("unknown pipeline settings")
    opts = DEFAULTS | overrides
    if (
        opts["encoding"] not in ("utf-8", "utf-8-sig", "utf-16", "latin-1", "cp1252")
        or opts["normalize"] not in ("none", "NFC", "NFKC")
        or opts["decimal"] not in (".", ",")
        or opts["delimiter"] not in (";", ",", "|", "\t")
        or type(opts["header"]) is not bool
        or type(opts["column"]) is not int
        or opts["column"] < 0
    ):
        raise ValueError(f"invalid settings {opts}")
    return opts


def render(number):
    return "0" if not number else format(number.normalize(), "f")


def parse(data, opts, requested):
    if opts["encoding"] == "utf-16" and not data.startswith(
        (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
    ):
        raise ValueError("UTF-16 requires a byte order mark")
    text = data.decode(opts["encoding"])
    if opts["normalize"] != "none":
        text = unicodedata.normalize(opts["normalize"], text)
    decimal = opts["decimal"]
    grouping = "," if decimal == "." else "."
    number = re.compile(
        rf"[+-]?(?:[0-9]+|[0-9]{{1,3}}(?:{re.escape(grouping)}[0-9]{{3}})+)(?:{re.escape(decimal)}[0-9]+)?"
    )
    records = {i: "missing" for i in requested}
    reader = csv.reader(
        io.StringIO(text, newline=""), delimiter=opts["delimiter"], strict=True
    )
    width = None
    count = 0
    with localcontext() as ctx:
        # <=64 digits per value (including fractional part) and <=2^20 rows.
        ctx.prec = 140
        total = Decimal(0)
        for i, row in enumerate(reader, 1):
            if width is None:
                width = len(row)
            if len(row) != width or opts["column"] >= width:
                raise ValueError(f"record {i}: wrong width")
            if i == 1 and opts["header"]:
                if i in requested:
                    records[i] = "header"
                continue
            token = row[opts["column"]].strip()
            if len(token) > 64 or not number.fullmatch(token):
                raise ValueError(f"record {i}: invalid amount")
            value = Decimal(token.replace(grouping, "").replace(decimal, "."))
            total += value
            count += 1
            if i in requested:
                records[i] = render(value)
        if not count:
            raise ValueError("no data records")
        return render(total), records


def questions(items):
    if not isinstance(items, list) or len(items) > 16:
        raise ValueError("expected at most 16 questions")
    for q in items:
        if not isinstance(q, dict) or type(q.get("cost")) is not int or q["cost"] <= 0:
            raise ValueError("each question needs a positive integer cost")
        if set(q) == {"field", "cost"} and q["field"] in DEFAULTS:
            continue
        if (
            set(q) == {"record", "cost"}
            and type(q["record"]) is int
            and q["record"] > 0
        ):
            continue
        raise ValueError("expected field name or one-based record number")
    return items


def distinguish(worlds, qs):
    pairs = [(a, b) for a, b in combinations(worlds, 2) if a["sum"] != b["sum"]]
    masks = [
        sum(
            1 << i
            for i, (a, b) in enumerate(pairs)
            if a["answers"][j] != b["answers"][j]
        )
        for j in range(len(qs))
    ]
    full = (1 << len(pairs)) - 1
    covered = 0
    for mask in masks:
        covered |= mask
    if covered != full:
        index = (full ^ covered).bit_length() - 1
        return {"status": "unresolved", "witness": [w["id"] for w in pairs[index]]}
    best = None
    for size in range(len(qs) + 1):
        for indices in combinations(range(len(qs)), size):
            key = (sum(qs[i]["cost"] for i in indices), size, indices)
            if best is not None and key >= best:
                continue
            cover = 0
            for i in indices:
                cover |= masks[i]
            if cover == full:
                best = key
    cost, _, chosen = best
    return {
        "status": "determined" if not pairs else "ask",
        "cost": cost,
        "chosen": list(chosen),
        "different_sum_pairs": len(pairs),
    }


def analyze(data, spec):
    if len(data) > LIMIT:
        raise ValueError("CSV exceeds 1 MiB")
    if not isinstance(spec, dict) or set(spec) != {"pipelines", "questions"}:
        raise ValueError("expected pipelines and questions")
    candidates = spec["pipelines"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 32:
        raise ValueError("expected 1–32 pipelines")
    qs = questions(spec["questions"])
    requested = {q["record"] for q in qs if "record" in q}
    worlds = []
    rejected = []
    for i, candidate in enumerate(candidates):
        opts = settings(candidate)
        try:
            total, records = parse(data, opts, requested)
        except (ValueError, csv.Error) as exc:
            rejected.append({"id": i, "error": str(exc)})
            continue
        answers = [
            opts[q["field"]] if "field" in q else records[q["record"]] for q in qs
        ]
        worlds.append({"id": i, "sum": total, "answers": answers})
    if not worlds:
        raise ValueError(f"no valid pipelines: {rejected}")
    return {
        "plan": distinguish(worlds, qs),
        "questions": qs,
        "worlds": worlds,
        "rejected": rejected,
    }


def resolve(report, answers):
    """Apply the selected questionnaire to a fresh report, preserving JSON types."""
    plan = report["plan"]
    if plan["status"] == "unresolved":
        raise ValueError("no sufficient questionnaire, add distinguishing questions")
    chosen = plan["chosen"]
    if not isinstance(answers, list) or len(answers) != len(chosen):
        raise ValueError(f"expected an array of {len(chosen)} replies in chosen order")
    survivors = []
    for world in report["worlds"]:
        expected = (world["answers"][i] for i in chosen)
        if all(
            type(a) is type(b) and a == b
            for a, b in zip(expected, answers, strict=True)
        ):
            survivors.append(world)
    if not survivors:
        raise ValueError("no valid pipeline matches those answers")
    totals = {w["sum"] for w in survivors}
    if len(totals) != 1:
        raise ValueError("the selected answers leave multiple totals")
    return {"sum": totals.pop(), "pipelines": [w["id"] for w in survivors]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    demo = commands.add_parser("demo")
    scan = commands.add_parser("analyze")
    scan.add_argument("csv", type=Path)
    scan.add_argument("spec", type=Path)
    for command in [demo, scan]:
        command.add_argument(
            "--answers",
            type=json.loads,
            default=argparse.SUPPRESS,
            help="JSON array in chosen order",
        )
    args = parser.parse_args()
    file = getattr(args, "csv", Path(__file__).with_name("demo.csv"))
    spec = getattr(args, "spec", Path(__file__).with_name("demo.json"))
    try:
        with file.open("rb") as stream:
            result = analyze(
                stream.read(LIMIT + 1), json.loads(spec.read_text(encoding="utf-8"))
            )
        if hasattr(args, "answers"):
            result = resolve(result, args.answers)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
