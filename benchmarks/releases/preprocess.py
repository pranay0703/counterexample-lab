"""Compare incremental build-order checks on a committed C++ source/header update."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from trials import ROOT, emit, trial

from buildbraid import Experiment

BEFORE = "47f684dcf33bb57fc69204c0b0e8e4f3e7a33e97"
AFTER = "3043aa6be4013a99df2ca99fe35ebd69384565e8"
FILES = ("count.cpp", "intervals.hpp")


def source(revision, name):
    return subprocess.check_output(
        ["git", "show", f"{revision}:roundpanel/native/{name}"], cwd=ROOT
    ).decode()


def fixture(folder, header):
    deps = "count.cpp intervals.hpp" if header else "count.cpp"
    makefile = f"""count.ii.gz: {deps}
\tc++ -std=c++17 -E -P count.cpp -o expanded
\tgzip -n -1 < expanded > count.ii.gz
\trm expanded
"""
    for name in FILES:
        (folder / name).write_text(source(BEFORE, name))
    (folder / "Makefile").write_text(makefile)
    # Apple ships GNU Make 3.81 with coarse timestamp handling. Tell
    # Make exactly which inputs changed using its documented -W option.
    (folder / "track.sh").write_text("""set -eu
for file in count.cpp intervals.hpp; do
    if ! cmp -s "$file" ".old-$file"; then
        cp "$file" ".old-$file"
        set -- "$@" -W "$file"
    fi
done
exec make -s -j1 "$@"
""")
    spec = {
        "sources": [*FILES, "Makefile", "track.sh"],
        "edits": {k: source(AFTER, k) for k in FILES},
        "artifact": "count.ii.gz",
        "command": ["sh", "track.sh"],
    }
    path = folder / "recipe.json"
    path.write_text(json.dumps(spec))
    return path


def run(repeats):
    report = {}
    for header in (False, True):
        with TemporaryDirectory() as name:
            path = fixture(Path(name), header)

            def audit(shared, path=path):
                exp = Experiment(path)
                return exp.search(reuse_start=shared), exp.builds

            reference, ordinary = audit(False)
            fast, shared = audit(True)
            if fast != reference:
                raise ValueError("fresh and cloned starts disagree")
            if header and fast["status"] != "no_order_divergence":
                raise ValueError("full-dependency control diverged")
            if not header:
                if fast["status"] != "divergence":
                    raise ValueError(
                        "missing dependency produced no witness, check timestamp resolution"
                    )
                if [x["equals_clean"] for x in fast["incremental"]] != [False, True]:
                    raise ValueError("unexpected incremental artifacts")
                if not Experiment(path).replay(fast)["reproduced"]:
                    raise ValueError("witness does not replay")
            runners = {
                "fresh": lambda audit=audit: audit(False)[0],
                "shared": lambda audit=audit: audit(True)[0],
            }
            timings = trial(runners, reference, repeats)
            report["complete" if header else "omitted"] = {
                "status": fast["status"],
                "builds": {"fresh": ordinary, "shared": shared},
                "clean_agreement": [
                    x["equals_clean"] for x in fast.get("incremental", [])
                ],
                "different_byte": fast.get("first_different_byte"),
                **timings,
            }
    return {
        "before": BEFORE,
        "after": AFTER,
        "tools": {
            cmd: subprocess.check_output(
                [cmd, "--version"], text=True, stderr=subprocess.STDOUT
            ).splitlines()[0]
            for cmd in ("c++", "make", "gzip")
        },
        "comparison": report,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repeats", type=int, choices=(2, 4, 6), default=6)
    emit(run(p.parse_args().repeats))
