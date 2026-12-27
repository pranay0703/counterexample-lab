"""Build and validate the optional native engines with no downloaded packages."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from integer_oracle import distribution

ROOT = Path(__file__).resolve().parents[1]
GO = ROOT / "watermarks/engine"
CPP = ROOT / "roundpanel/native"
PYTHON = sys.executable
CXX = os.environ.get("CXX", "c++")
FLAGS = ("-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-fno-fast-math")
ENV = {
    **os.environ,
    "GOMAXPROCS": "1",
    "GOTOOLCHAIN": "local",
    "GOPROXY": "off",
    "GOWORK": "off",
    "GOFLAGS": "-p=1",
    "PYTHONHASHSEED": "0",
}


def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, env=ENV, timeout=180, check=True)


def build(folder):
    schedule = folder / "window-count"
    tree = folder / "tree-count"
    run("go", "build", "-trimpath", "-o", schedule, ".", cwd=GO)
    run(CXX, *FLAGS, CPP / "count.cpp", "-o", tree)
    return schedule, tree


def verify(folder):
    schedule, tree = build(folder)
    run("go", "test", "-count=1", "./...", cwd=GO)
    run("go", "vet", "./...", cwd=GO)
    run(PYTHON, GO / "crosscheck.py", schedule)
    run(PYTHON, GO.parent / "catalog/order_statistics.py", "--engine", schedule)
    run(PYTHON, CPP.parent / "field/test_resident.py")
    run(CXX, *FLAGS, CPP / "tests.cpp", "-o", folder / "test-trees")
    run(folder / "test-trees")
    run(PYTHON, CPP / "differential.py", "--engine", tree)
    run(PYTHON, "-m", "unittest", "discover", "-s", "benchmarks")

    case = ROOT / "roundpanel/stress.json"
    expected = distribution(json.loads(case.read_text()))
    actual = json.loads(
        subprocess.check_output(
            [PYTHON, ROOT / "roundpanel/native.py", case, "--engine", tree],
            env=ENV,
            timeout=30,
        )
    )
    if any(actual[k] != v for k, v in expected.items()):
        raise RuntimeError("native multiplicities differ from integer arithmetic")
    print(f"Integer oracle confirms {actual['compatible_count']:,} matching trees.")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify(Path(directory))
