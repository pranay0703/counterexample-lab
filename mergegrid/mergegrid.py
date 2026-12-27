"""Map non-monotone semantic interactions between two linear Git histories."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

MAX_PAIRS = 256


def clean_env():
    return {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_OPTIONAL_LOCKS": "0",
    }


def git(repo, *args, env=None, conflict_ok=False):
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=False,
        env=env or clean_env(),
        capture_output=True,
        timeout=30,
    )
    if result.returncode == 1 and conflict_ok:
        return None
    if result.returncode:
        raise ValueError(
            result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed"
        )
    return result.stdout.decode().strip()


def history(repo, base, tip):
    commits = git(
        repo, "rev-list", "--parents", f"--max-count={MAX_PAIRS + 1}", f"{base}..{tip}"
    ).splitlines()
    if not commits or len(commits) > MAX_PAIRS:
        raise ValueError("both branches must diverge and fit the pair budget")
    previous = base
    ids = []
    for entry in reversed(commits):
        current, *parents = entry.split()
        if parents != [previous]:
            raise ValueError("each post-base history must be linear")
        ids.append(current)
        previous = current
    return ids


def frontier(points):
    """Minimal known failures in the coordinatewise partial order."""
    result = []
    best_column = float("inf")
    for row, column in sorted(points):
        if column < best_column:
            result.append((row, column))
            best_column = column
    return result


def frontier_bounds(cells):
    """Exact membership bounds over binary completions of unobserved cells."""
    failures = set()
    missing = set()
    for i, row in enumerate(cells):
        for j, value in enumerate(row):
            if value == "fail":
                failures.add((i, j))
            elif value in ("blocked", "unknown", "conflict"):
                missing.add((i, j))
            elif value != "pass":
                raise ValueError("unrecognized cell status")

    # An observed failure remains minimal even against the completion in
    # which every missing cell fails iff it survives every completion.
    guaranteed = failures.intersection(frontier(failures | missing))
    # For each potential failure, let every *other* missing cell pass.
    # Only observed failures can then strictly precede this candidate.
    candidates = [
        (i, j)
        for i, j in sorted(missing)
        if not any(x <= i and y <= j for x, y in failures)
    ]
    return {
        "guaranteed": sorted(guaranteed),
        "possible": sorted(frontier(failures) + candidates),
    }


def islands(points):
    todo = set(points)
    groups = []
    while todo:
        stack = [min(todo)]
        todo.remove(stack[0])
        group = []
        while stack:
            i, j = stack.pop()
            group.append((i, j))
            for neighbor in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if neighbor in todo:
                    todo.remove(neighbor)
                    stack.append(neighbor)
        groups.append(sorted(group))
    return groups


def check(repo, env, tree, command, timeout):
    # Keep both the index and the working files outside the source repository.
    with TemporaryDirectory(dir=repo.parent) as directory:
        target = Path(directory) / "tree"
        target.mkdir()
        git(
            repo,
            f"--work-tree={target}",
            "read-tree",
            "--reset",
            "-u",
            tree,
            env={**env, "GIT_INDEX_FILE": str(target.parent / "index")},
        )
        try:
            status = subprocess.run(
                command,
                cwd=target,
                check=False,
                timeout=timeout,
                env=clean_env(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            ).returncode
        except subprocess.TimeoutExpired:
            return "unknown"
        return {0: "pass", 1: "fail"}.get(status, "unknown")


def scan(source, left, right, command, *, timeout=10, pair=False):
    if not command or timeout <= 0:
        raise ValueError("provide a positive timeout and a check command")
    a, b = [
        git(source, "rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")
        for rev in (left, right)
    ]
    base = git(source, "merge-base", "--all", a, b)
    if len(base.splitlines()) != 1:
        raise ValueError("expected a unique merge base")
    rows = [a] if pair else history(source, base, a)
    cols = [b] if pair else history(source, base, b)
    if len(rows) * len(cols) > MAX_PAIRS:
        raise ValueError(f"more than {MAX_PAIRS} pairs, shorten one branch")
    objects = git(
        source, "rev-parse", "--path-format=absolute", "--git-path", "objects"
    )
    if os.pathsep in objects:
        raise ValueError("object path contains search-path separator")
    fmt = git(source, "rev-parse", "--show-object-format")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        repo = root / "scratch"
        git(root, "init", "-q", f"--object-format={fmt}", str(repo))
        env = {**clean_env(), "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects}
        controls = {
            oid: check(repo, env, oid, command, timeout) for oid in [base, *rows, *cols]
        }
        if controls[base] != "pass":
            raise ValueError("base check must pass")
        cells = []
        failures = set()
        for i, x in enumerate(rows):
            row = []
            for j, y in enumerate(cols):
                if controls[x] != "pass" or controls[y] != "pass":
                    row.append("blocked")
                    continue
                tree = git(
                    repo, "merge-tree", "--write-tree", x, y, env=env, conflict_ok=True
                )
                status = (
                    "conflict"
                    if tree is None
                    else check(repo, env, tree.splitlines()[0], command, timeout)
                )
                if status == "fail":
                    failures.add((i, j))
                row.append(status)
            cells.append(row)
    return {
        "base": base,
        "rows": rows,
        "columns": cols,
        "controls": controls,
        "cells": cells,
        "observed_frontier": frontier(failures),
        "frontier_bounds": frontier_bounds(cells),
        "islands": islands(failures),
    }


def fixture(repo):
    git(repo, "init", "-q")
    (repo / "check.py").write_text(
        'from pathlib import Path\na, b = [Path(name).read_text() for name in ("a","b")]\n'
        'raise SystemExit(int(a + b in {"13", "31", "33"}))\n'
    )

    def commit(path, v):
        (repo / path).write_text(str(v))
        git(repo, "add", ".")
        git(
            repo,
            "-c",
            "user.email=demo@example.invalid",
            "-c",
            "user.name=Demo",
            "commit",
            "-qm",
            f"{path}={v}",
        )

    (repo / "b").write_text("0")
    commit("a", 0)
    base = git(repo, "rev-parse", "HEAD")
    for branch in ("a", "b"):
        git(repo, "switch", "-qc", branch + "side", base)
        for v in range(1, 5):
            commit(branch, v)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("demo")
    for name in ("scan", "pair"):
        p = modes.add_parser(name)
        p.add_argument("--timeout", type=int, default=10)
        p.add_argument("repo", type=Path)
        p.add_argument("left")
        p.add_argument("right")
        p.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.mode == "demo":
            with TemporaryDirectory() as tmp:
                fixture(Path(tmp))
                result = scan(Path(tmp), "aside", "bside", [sys.executable, "check.py"])
        else:
            result = scan(
                args.repo,
                args.left,
                args.right,
                args.command,
                timeout=args.timeout,
                pair=args.mode == "pair",
            )
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
