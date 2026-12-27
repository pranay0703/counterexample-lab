"""Package-compatibility questions over frozen Python distribution metadata."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def registry():
    return json.loads((HERE / "pypi.json").read_text())


def grid():
    source = registry()
    return {
        "rows": ["fastapi@" + name for name in source["accepted"]],
        "columns": ["starlette@" + name for name in source["starlette"]],
        "cells": [
            ["pass" if name in valid else "fail" for name in source["starlette"]]
            for valid in source["accepted"].values()
        ],
    }


def policy(start):
    # Six consecutive FastAPI releases. Keep one supported Starlette release
    # per distinct constraint first, then fill in the other releases in order.
    data = registry()
    accepted = data["accepted"]
    left = list(accepted)[start : start + 6]
    if len(left) != 6:
        raise ValueError("expected a full six-release window")
    right = list(dict.fromkeys([accepted[v][0] for v in left] + data["starlette"]))[:6]
    pairs = [(x, y) for x in left for y in right if y in accepted[x]]

    def choices(x, y):
        if (x, y) in pairs:
            return ["keep"]
        return [
            "starlette=" + b if a == x else "fastapi=" + a
            for a, b in pairs
            if a == x or b == y
        ]

    return {
        "left": [{"id": v, "visible": "fastapi"} for v in left],
        "right": [{"id": v, "visible": "starlette"} for v in right],
        "allowed": [[choices(x, y) for y in right] for x in left],
    }
