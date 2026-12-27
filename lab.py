"""Run the collection serially. Individual programs are independent."""

import argparse
import json
import subprocess
import sys
import unittest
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
    "save_recovery": lambda r: (
        f"{len(r['selected'])} flushes cover {r['crashes']} modeled crashes for cost {r['cost']}"
    ),
    "watermarks": lambda r: (
        f"{r['lossless']} of {r['schedules']} delivery orders lose no records. {len(r['plan']['selected'])} fences suffice"
    ),
    "query_rehearsal": lambda r: (
        f"{r['original_rows']} rows → {r['kept_rows']}, leaving a {r['delta']}-step gap on SQLite {r['sqlite_version']}"
    ),
    "stack_samples": lambda r: (
        f"{r['timelines']} possible executions. {len(r['fixed'])} fixed inspections or {r['adaptive_depth']} adaptive"
    ),
    "join_timing": lambda r: (
        f"{r['assignments']} feasible clock alignments, {len(r['outcomes'])} outcomes, {len(r['chosen'])} timers resolve them"
    ),
    "exposure": lambda r: (
        f"sample at {r['recommended_time']} to narrow the score range from width {r['width']} to at most {r['worst_remaining']['width']}"
    ),
    "outage": lambda r: (
        f"{r['histories']:,} histories. Longest outage ranges from {r['minimum']['ticks']} to {r['maximum']['ticks']} ticks"
    ),
    "connections": lambda r: (
        f"{len(r['replay'])} timetables, at most {r['worst_regret']} ticks behind a rider with perfect information"
    ),
}

TRACKS = {
    "storage": (
        "cutledger",
        "save_recovery",
        "rollword",
        "query_rehearsal",
        "suffixstate",
    ),
    "releases": ("mergegrid", "buildbraid", "wirecaps", "intenttags", "roundpanel"),
    "timing": ("watermarks", "join_timing", "skewproof", "tzprobe", "connections"),
    "measurements": ("stack_samples", "scrapetwins", "sumfork", "exposure", "outage"),
}


def catalog():
    """Fail fast when a project, its tests or its entry in the catalog disappears."""
    projects = [name for track in TRACKS.values() for name in track]
    if len(set(projects)) != len(projects) or set(projects) != set(HIGHLIGHTS):
        raise ValueError("Each experiment needs one track and a result summary")
    titles = {}
    for name in projects:
        folder = ROOT / name
        if not (folder / f"{name}.py").is_file() or not any(folder.glob("test_*.py")):
            raise ValueError(f"Missing program or tests in {name}")
        header = (folder / "README.md").read_text(encoding="utf-8").splitlines()[0]
        if not header.startswith("# ") or not header[2:].strip():
            raise ValueError(f"Missing title in {name}")
        titles[name] = header[2:]
    return titles


def run_tests(folder):
    # One interpreter per project avoids collisions between standalone modules.
    suite = unittest.defaultTestLoader.discover(str(folder), pattern="test_*.py")
    if not suite.countTestCases():
        raise SystemExit(f"No tests found in {folder.name}")
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    titles = catalog()
    parser.add_argument("action", choices=("list", "demo", "test"))
    parser.add_argument(
        "target",
        nargs="?",
        choices=[*TRACKS, *titles],
        help="track or individual project",
    )
    parser.add_argument(
        "--json", action="store_true", help="emit a single JSON object for list or demo"
    )
    args = parser.parse_args()
    if args.action == "test":
        if args.json:
            parser.error("--json applies to list and demo")
        if args.target in titles:
            run_tests(ROOT / args.target)
            return
    results = {}
    for track, projects in TRACKS.items():
        if args.target and args.target not in (track, *projects):
            continue
        if not args.json:
            print(f"\n{track.upper()}", flush=True)
        for name in projects:
            if args.target and args.target not in (track, name):
                continue
            folder = ROOT / name
            if args.action == "test":
                print(titles[name], flush=True)
                subprocess.run(
                    [sys.executable, str(Path(__file__).resolve()), "test", name],
                    cwd=folder,
                    check=True,
                )
                continue
            line = titles[name]
            results[name] = {"title": line, "track": track}
            if args.action == "demo":
                result = json.loads(
                    subprocess.check_output(
                        [sys.executable, f"{name}.py", "demo"], cwd=folder
                    )
                )
                results[name]["report"] = result
                line = HIGHLIGHTS[name](result)
            if not args.json:
                print(f"  {name:17} {line}", flush=True)
    if args.json:
        print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
