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
