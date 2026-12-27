"""Run the C++ interval counter and independently replay its witness."""

import argparse
import json
import math
import struct
import subprocess
from pathlib import Path

from roundpanel import DEMO, evaluate, number


def encode(panel):
    """Bridge JSON and C++ through binary64 words, preserving the sign of zero."""
    if not isinstance(panel, list) or not 1 <= len(panel) <= 32:
        raise ValueError("expected 1..32 rows")
    width = len(panel[0]["x"])
    if not 2 <= width <= 37:
        raise ValueError("expected width 2..37")
    lines = [f"{len(panel)} {width}"]
    for row in panel:
        if not isinstance(row["x"], list) or len(row["x"]) != width:
            raise ValueError("inconsistent row widths")
        words = (struct.pack(">d", number(v)).hex() for v in [*row["x"], row["sum"]])
        lines.append(" ".join(words))
    return "\n".join(lines) + "\n"


def verify(panel, report):
    n = len(panel[0]["x"])
    total = math.comb(2 * n - 2, n - 1) // n
    matches = report["compatible_count"]
    if (
        type(report["searched"]) is not int
        or report["searched"] != total
        or type(matches) is not int
        or not 0 <= matches <= total
    ):
        raise ValueError("invalid tree counts")
    if "prefix_matches" in report:
        prefix = report["prefix_matches"]
        if (
            not isinstance(prefix, list)
            or len(prefix) != len(panel)
            or any(type(n) is not int or not 0 <= n <= total for n in prefix)
            or prefix[-1] != matches
            or prefix != sorted(prefix, reverse=True)
        ):
            raise ValueError("inconsistent prefix counts")
    tokens = report["postfix"]
    if not isinstance(tokens, list) or len(tokens) != (2 * n - 1 if matches else 0):
        raise ValueError("missing or unexpected witness")
    if not matches:
        return None

    stack = []
    leaf = 0
    for token in tokens:
        if type(token) is not int:
            raise ValueError("invalid token")
        if token == -1 and len(stack) >= 2:
            right = stack.pop()
            stack.append((stack.pop(), right))
        elif token == leaf:
            stack.append(leaf)
            leaf += 1
        else:
            raise ValueError("invalid postfix expression")
    if leaf != n or len(stack) != 1:
        raise ValueError("witness does not cover this panel")
    for row in panel:
        actual = evaluate(stack[0], list(map(number, row["x"])))
        if actual.hex() != number(row["sum"]).hex():
            raise ValueError("tree failed independent replay")
    return stack[0]


def compare_kernels(inputs, targets, engine):
    """Count every target vector on one shared panel and replay each witness."""
    if not isinstance(targets, dict) or not 1 <= len(targets) <= 32:
        raise ValueError("expected 1..32 named targets")
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 32:
        raise ValueError("expected 1..32 input vectors")
    panels = {}
    for key, vector in targets.items():
        if not isinstance(key, str) or not key or not isinstance(vector, list):
            raise ValueError("expected nonempty kernel names with arrays of sums")
        panels[key] = [
            {"x": x, "sum": number(y)} for x, y in zip(inputs, vector, strict=True)
        ]
    first, *extra = panels.values()
    payload = encode(first) + str(len(extra)) + "\n"
    for rows in extra:
        payload += " ".join(struct.pack(">d", r["sum"]).hex() for r in rows) + "\n"
    result = subprocess.run(
        [engine, "--batch"], input=payload, capture_output=True, text=True, timeout=30
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "interval counter failed")
    reports = dict(zip(panels, json.loads(result.stdout), strict=True))
    for name, report in reports.items():
        report["witness"] = verify(panels[name], report)
        del report["postfix"]
    return reports


def count(panel, engine):
    result = subprocess.run(
        [engine], input=encode(panel), capture_output=True, text=True, timeout=30
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "interval counter failed")
    report = json.loads(result.stdout)
    report["witness"] = verify(panel, report)
    del report["postfix"]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", help="JSON file or demo")
    parser.add_argument(
        "--engine", type=Path, required=True, help="trusted compiled count executable"
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="read an object with inputs and named targets",
    )
    args = parser.parse_args()
    try:
        if args.panel == "demo":
            data = DEMO
        else:
            path = Path(args.panel)
            if path.stat().st_size > 131072:
                raise ValueError("panel exceeds 128 KiB")
            data = json.loads(path.read_text(encoding="utf-8"))
        result = (
            compare_kernels(data["inputs"], data["targets"], args.engine.resolve())
            if args.batch
            else count(data, args.engine.resolve())
        )
        print(json.dumps(result, indent=2))
    except (
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        OSError,
        subprocess.TimeoutExpired,
    ) as exc:
        parser.error(str(exc))
