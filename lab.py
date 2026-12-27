"""Run the collection serially. Individual programs are independent."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def packet(result):
    if "solution" in result:
        return f"raw bytes {result['baseline']} → {result['solution']['sizes']}"
    return f"caps {result['minimum_conflict']} conflict on zlib {result['zlib']}"


HIGHLIGHTS = {
    "mergegrid": lambda r: (
        f"{len(r['islands'])} failure islands, tip pair = {r['cells'][-1][-1]}"
    ),
    "rollword": lambda r: (
        f"{' → '.join(r['route'])} loses the invariant after {len(r['word'])} requests"
    ),
    "cutledger": lambda r: (
        f"no common cut for {', '.join(r['minimum_conflict'])}. Recopy {', '.join(r['repair']['recopy'])} at cut {r['repair']['cut']}"
    ),
    "buildbraid": lambda r: (
        f"first artifact difference at byte {r['first_different_byte']} across {r['builds']} builds"
    ),
    "roundpanel": lambda r: (
        f"{r['searched']} trees → {len(r['compatible'])} survivors → at most {r['probe']['worst_remaining']} after one probe"
    ),
    "tzprobe": lambda r: (
        f"{len(r['chosen'])} weekly series distinguish {len(r['observations'])} rule releases"
    ),
    "sumfork": lambda r: (
        f"{len(r['worlds'])} interpretations, ask questions {r['plan']['chosen']} for cost {r['plan']['cost']}"
    ),
    "scrapetwins": lambda r: (
        f"{r['histories']} histories, {len(r['frontier'])} efficient monitoring budgets"
    ),
    "skewproof": lambda r: (
        f"retry offsets {r['best_worst_case']['delays']}, worst unfinished jobs = {r['best_worst_case']['score'][0]}"
    ),
    "intenttags": lambda r: (
        f"minimum alphabet of {r['alphabet']} tags for {len(r['merge'])} message pairs"
    ),
    "suffixstate": lambda r: (
        f"{r['tag_bits']} extra bit, {len(r['rows'])} reachable tagged snapshots"
    ),
    "wirecaps": packet,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("demo", "test"))
    parser.add_argument("project", nargs="?", choices=list(HIGHLIGHTS))
    args = parser.parse_args()
    for name in [args.project] if args.project else HIGHLIGHTS:
        folder = ROOT / name
        if args.action == "test":
            print(f"\n{name}", flush=True)
            subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-p", f"test_{name}.py"],
                cwd=folder,
                check=True,
            )
        else:
            result = json.loads(
                subprocess.check_output(
                    [sys.executable, f"{name}.py", "demo"], cwd=folder
                )
            )
            print(f"{name:13} {HIGHLIGHTS[name](result)}", flush=True)


if __name__ == "__main__":
    main()
