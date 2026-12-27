"""Find shortest edit permutations that break incremental build confluence."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from itertools import combinations, permutations
from pathlib import Path
from tempfile import TemporaryDirectory


def valid(name):
    if (
        not isinstance(name, str)
        or not name
        or Path(name).is_absolute()
        or any(p in ("", ".", "..") for p in name.split("/"))
    ):
        raise ValueError("use normalized relative file names")
    return name


class Experiment:
    def __init__(self, recipe):
        spec = json.loads(recipe.read_text(encoding="utf-8"))
        names = spec["sources"]
        if not isinstance(names, list) or not 1 <= len(names) <= 64:
            raise ValueError("list 1..64 source files")
        self.original = {valid(n): self.read(recipe.parent / n) for n in names}
        if len(self.original) != len(names):
            raise ValueError("duplicate source")
        edits = spec["edits"]
        if (
            not isinstance(edits, dict)
            or not 2 <= len(edits) <= 3
            or not edits.keys() <= self.original.keys()
        ):
            raise ValueError("choose 2 or 3 different source files to edit")
        self.edits = {}
        for name, text in edits.items():
            if (
                not isinstance(text, str)
                or len(text.encode()) > 65536
                or text.encode() == self.original[name]
            ):
                raise ValueError(
                    "edits must change the source with at most 64 KiB of UTF-8"
                )
            self.edits[name] = text.encode()
        self.artifact = valid(spec["artifact"])
        if self.artifact in self.original:
            raise ValueError("artifact is also a source")
        cmd = spec["command"]
        if (
            not isinstance(cmd, list)
            or not cmd
            or not all(isinstance(s, str) for s in cmd)
        ):
            raise ValueError("command must be an argument vector")
        self.command = [sys.executable if part == "{python}" else part for part in cmd]
        # Bind replay to the logical recipe. Keep the interpreter token portable
        # and omit paths to the local working directory and source contents.
        manifest = {
            "sources": {
                n: hashlib.sha256(data).hexdigest() for n, data in self.original.items()
            },
            "edits": {
                n: hashlib.sha256(data).hexdigest() for n, data in self.edits.items()
            },
            "command": cmd,
            "artifact": self.artifact,
        }
        canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
        self.input_digest = hashlib.sha256(canonical.encode("ascii")).hexdigest()
        self.builds = 0

    @staticmethod
    def read(path):
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 1048576:
            raise ValueError(f"expected ordinary file up to 1 MiB: {path.name}")
        return path.read_bytes()

    def build(self, root, expected):
        self.builds += 1
        subprocess.run(
            self.command,
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            timeout=10,
            check=True,
        )
        if any(self.read(root / name) != data for name, data in expected.items()):
            raise ValueError("build changed declared input bytes")
        return self.read(root / self.artifact)

    def _seed(self, root, expected):
        for name, data in expected.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return self.build(root, expected)

    def _apply(self, root, order):
        expected = self.original.copy()
        for name in order:
            expected[name] = self.edits[name]
            (root / name).write_bytes(expected[name])
            artifact = self.build(root, expected)
        return artifact

    def run(self, order, clean):
        expected = self.original.copy()
        with TemporaryDirectory() as folder:
            root = Path(folder)
            if clean:
                expected.update((name, self.edits[name]) for name in order)
            initial = self._seed(root, expected)
            return initial if clean or not order else self._apply(root, order)

    def _branch(self, order, starts):
        outputs = []
        for seed in starts:
            with TemporaryDirectory() as directory:
                branch = Path(directory) / "branch"
                shutil.copytree(seed, branch, symlinks=True)
                outputs.append(self._apply(branch, order))
        if outputs[0] != outputs[1]:
            raise ValueError("unstable repeated build, no conclusion")
        return outputs[0]

    def stable(self, order, clean=False):
        first = self.run(order, clean)
        if first != self.run(order, clean):
            raise ValueError("unstable repeated build, no conclusion")
        return first

    def replay(self, recorded):
        if (
            not isinstance(recorded, dict)
            or recorded.get("inputs_sha256") != self.input_digest
        ):
            raise ValueError(
                "missing or changed recipe or sources, capture a new witness"
            )
        orders = recorded["orders"]
        if (
            not isinstance(orders, list)
            or len(orders) != 2
            or not all(isinstance(order, list) for order in orders)
        ):
            raise ValueError("expected two recorded order arrays")
        actual = self.compare(*orders)
        expected = {
            k: v for k, v in recorded.items() if k not in ("builds", "reproduced")
        }
        if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise ValueError("witness changed")
        return dict(actual, reproduced=True)

    def compare(self, left, right):
        if (
            set(left) != set(right)
            or len(set(left)) != len(left)
            or len(left) != len(right)
            or left == right
            or not set(left) <= self.edits.keys()
        ):
            raise ValueError("expected distinct permutations of the same edits")
        return self.witness(left, self.stable(left), right, self.stable(right))

    def witness(self, left, a, right, b):
        if a == b:
            raise ValueError("orders agree, no divergence reproduced")
        clean = self.stable(sorted(left), clean=True)
        first_difference = next(
            (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y),
            min(len(a), len(b)),
        )

        def describe(data):
            return {
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
                "equals_clean": data == clean,
                "preview": data[:128].decode("utf-8", "replace"),
            }

        return {
            "status": "divergence",
            "inputs_sha256": self.input_digest,
            "orders": [list(left), list(right)],
            "incremental": [describe(a), describe(b)],
            "clean": describe(clean),
            "first_different_byte": first_difference,
        }

    def search(self, *, reuse_start=False):
        if not reuse_start:
            return self._search(self.stable)
        # Opt in only if the build tree is self-contained and relocatable.
        # Keep two independent cold builds, so unstable outputs remain observable.
        with TemporaryDirectory() as directory:
            starts = [Path(directory) / name for name in ("first", "second")]
            initial = []
            for root in starts:
                initial.append(self._seed(root, self.original))
                for path in root.rglob("*"):
                    if path.is_symlink() or not (path.is_dir() or path.is_file()):
                        raise ValueError("shared starts require ordinary files")
            if initial[0] != initial[1]:
                raise ValueError("unstable baseline, no conclusion")
            return self._search(lambda order: self._branch(order, starts))

    def _search(self, run):
        for length in range(2, len(self.edits) + 1):
            for subset in combinations(sorted(self.edits), length):
                baseline = run(subset)
                for other in permutations(subset):
                    if other == subset:
                        continue
                    output = run(other)
                    if output != baseline:
                        return self.witness(subset, baseline, other, output)
        return {"status": "no_order_divergence"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", help="trusted JSON recipe or demo")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--reuse-start",
        action="store_true",
        help="clone two independently built, relocatable baseline trees",
    )
    mode.add_argument(
        "--replay", type=Path, help="rerun a saved order pair and compare results"
    )
    args = parser.parse_args()
    try:
        recipe = (
            Path(__file__).with_name("fixture") / "recipe.json"
            if args.recipe == "demo"
            else Path(args.recipe)
        )
        experiment = Experiment(recipe)
        if args.replay:
            recorded = json.loads(args.replay.read_text())
            actual = experiment.replay(recorded)
        else:
            actual = experiment.search(reuse_start=args.reuse_start)
        print(json.dumps({**actual, "builds": experiment.builds}, indent=2))
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
