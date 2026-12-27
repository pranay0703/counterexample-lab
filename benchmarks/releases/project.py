"""Freeze only the PyPI metadata used in the release exercises."""

import json
import subprocess
from pathlib import Path

from packaging.requirements import Requirement
from packaging.version import Version

HERE = Path(__file__).resolve().parent


def fetch(name):
    raw = subprocess.check_output(
        [
            "curl",
            "-fsSL",
            "--max-time",
            "25",
            "--max-filesize",
            "5000000",
            f"https://pypi.org/pypi/{name}/json",
        ]
    )
    return json.loads(raw)


def extract():
    bounds = {}
    for i in range(100, 116):
        release = f"0.{i}.0"
        meta = fetch(f"fastapi/{release}")
        deps = [Requirement(v) for v in meta["info"]["requires_dist"]]
        (dep,) = [d for d in deps if d.name == "starlette"]
        if dep.marker:
            raise ValueError("unexpected conditional Starlette dependency")
        bounds[release] = str(dep.specifier)
    stars = fetch("starlette")["releases"]
    releases = sorted(
        [
            v
            for v, files in stars.items()
            if files
            and not Version(v).is_prerelease
            and not any(f["yanked"] for f in files)
        ],
        key=Version,
    )
    selected = [
        max(
            (
                r
                for r in releases
                if Version(r).release[:2] == (0, minor)
                and not Version(r).is_postrelease
            ),
            key=Version,
        )
        for minor in range(27, 39)
    ]
    rows = {
        name: [
            r
            for r in selected
            if r in Requirement("starlette" + bounds[name]).specifier
        ]
        for name in bounds
    }
    result = {"requirements": bounds, "starlette": selected, "accepted": rows}
    return json.dumps(result, indent=2) + "\n"


if __name__ == "__main__":
    print(extract(), end="")
