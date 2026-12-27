"""Cross-check public workloads, without using elapsed time as a correctness test."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from toolchain import CPP, CXX, ENV, FLAGS, PYTHON, ROOT

THREADS = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
}


def exercise(script, *arguments):
    program = ROOT / script
    result = subprocess.check_output(
        [PYTHON, program, *arguments],
        env=ENV | THREADS,
        timeout=150,
        cwd=program.parent,
    )
    return json.loads(result)


def check_archive(program, fields, *args):
    record = ROOT / program
    archive = json.loads(record.with_name("macos-arm64.json").read_text())
    current = exercise(program, *args)
    for field in fields:
        if current[field] != archive[field]:
            raise RuntimeError(f"{program} differs from the archive in {field}")
    return current


def verify():
    with TemporaryDirectory(prefix="counterexample field ") as directory:
        engine = Path(directory) / "reduction"
        subprocess.run(
            [CXX, *FLAGS, CPP / "count.cpp", "-o", engine], check=True, timeout=90
        )
        # Hardware and library versions can change the observations. Compare
        # algorithms locally, then separately attribute the archived sums.
        annual = exercise("roundpanel/field/experiment.py", "--engine", engine)
        exercise("roundpanel/field/rank_trial.py", "--engine", engine)
        library = Path(directory) / "resident.so"
        subprocess.run(
            [CXX, *FLAGS, "-shared", "-fPIC", CPP / "resident.cpp", "-o", library],
            check=True,
            timeout=90,
        )
        for script in ("resident_trial", "grouped_trial"):
            exercise(
                f"roundpanel/field/{script}.py",
                "--engine",
                engine,
                "--library",
                library,
                "--check",
            )
        paired = exercise("roundpanel/field/scale.py", "--engine", engine)
        print(
            f"NOAA: {len(annual['all_years'])} local reducers checked against "
            f"enumeration and {len(paired['panels'])} long panels against integer arithmetic.",
            flush=True,
        )
    distilled = exercise("roundpanel/field/distill.py")
    subprocess.run(
        [PYTHON, ROOT / "benchmarks/check_panels.py"],
        input=json.dumps(distilled).encode(),
        env=ENV | THREADS,
        check=True,
        timeout=150,
    )
    exercise("scrapetwins/lighthouse/percentiles.py", "--check")
    exercise("watermarks/catalog/marginals.py", "--check")
    exercise("watermarks/catalog/indexed.py", "--check")
    for flags in ([], ["--hourly"]):
        exercise("watermarks/catalog/race.py", "--check", *flags)
    histograms = check_archive(
        "scrapetwins/lighthouse/compare.py", ("bounds", "observed"), "--pairs", "2"
    )
    print(
        f"Lighthouse: {len(histograms['bounds'])} captures agree with HiGHS.",
        flush=True,
    )
    catalog = check_archive(
        "watermarks/catalog/compare.py", ("cases",), "--repeats", "3"
    )
    sweep = exercise("watermarks/catalog/crossover.py", "--formula")
    stored = json.loads(
        (ROOT / "watermarks/catalog/formula-macos-arm64.json").read_text()
    )
    for actual, expected in zip(sweep["sweep"], stored["sweep"], strict=True):
        for field in ("records_each", "schedules", "states", "dropped_orders"):
            if actual[field] != expected[field]:
                raise RuntimeError(f"crossover differs from archive in {field}")
    total = sum(case["orders"] for case in catalog["cases"].values())
    print(
        f"USGS: NetworkX, C++ and Go agree over {total:,} orders. Native formula passes all five lengths.",
        flush=True,
    )


if __name__ == "__main__":
    verify()
