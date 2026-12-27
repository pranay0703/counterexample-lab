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

    return replay_postfix(panel, tokens)


def replay_postfix(panel, tokens):
    """Check a single ordered tree independently of any reported multiplicity."""
    n = len(panel[0]["x"])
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


def _encode_targets(inputs, targets):
    """Preserve the target order across payload generation and replay."""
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
    return payload, panels


def _run(engine, payload, *args):
    result = subprocess.run(
        [engine, *args], input=payload, capture_output=True, text=True, timeout=30
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "interval counter failed")
    return json.loads(result.stdout)


def _replay(panels, raw):
    reports = dict(zip(panels, raw, strict=True))
    for name, report in reports.items():
        report["witness"] = verify(panels[name], report)
        del report["postfix"]
    return reports


def compare_kernels(inputs, targets, engine):
    """Count every target vector on one shared panel and replay each witness."""
    payload, panels = _encode_targets(inputs, targets)
    return _replay(panels, _run(engine, payload, "--batch"))


def compare_ranks(inputs, targets, engine):
    """Count ordered trees at widths up to 12 without materializing all observations."""
    payload, panels = _encode_targets(inputs, targets)
    return _replay(panels, _run(engine, payload, "--ranks"))


def compare_panels(groups, engine):
    """Share one launch across independent panels, each with its own targets."""
    if not isinstance(groups, list) or not 1 <= len(groups) <= 8:
        raise ValueError("expected 1..8 panels")
    encoded = [_encode_targets(inputs, targets) for inputs, targets in groups]
    request = f"{len(groups)}\n" + "".join(data for data, _ in encoded)
    raw = _run(engine, request, "--panels")
    return [
        _replay(panels, result)
        for (_, panels), result in zip(encoded, raw, strict=True)
    ]


def count(panel, engine):
    report = _run(engine, encode(panel))
    report["witness"] = verify(panel, report)
    del report["postfix"]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", help="JSON file or demo")
    parser.add_argument(
        "--engine", type=Path, required=True, help="trusted compiled count executable"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--ranks",
        action="store_true",
        help="same as --batch for panels with up to 12 operands, using dense tree ranks",
    )
    mode.add_argument(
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
        if args.batch or args.ranks:
            runner = compare_ranks if args.ranks else compare_kernels
            result = runner(data["inputs"], data["targets"], args.engine.resolve())
        else:
            result = count(data, args.engine.resolve())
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
