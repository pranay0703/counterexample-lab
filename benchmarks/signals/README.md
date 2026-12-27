# Signals between measurements

Four experiments share two recorded workloads. The inputs and the associated inferences are deliberately separate. All checks run offline.

## A full day at The Battery

[NOAA CO-OPS](https://api.tidesandcurrents.noaa.gov/api/prod/) returned 240 verified six-minute water heights at [station 8518750, The Battery](https://tidesandcurrents.noaa.gov/stationhome.html?id=8518750), January 1, 2025 GMT. Heights are meters relative to mean lower low water. [The export](battery.csv) preserves every row and field. Only a trailing space at the end of the header was removed. The original SHA-256 was `6b97b487ed4e463e35957ff7780254ca395939abbeb39d083027cfe8a64c22f4`. Revisions to the NOAA archive may change the export. From this directory, check a fresh copy with

```sh
curl -fsS "$(python3 -c 'import inputs; print(inputs.SOURCE)')" | sed 's/ *$//' | cmp - battery.csv
```

[Projection code](inputs.py) checks timestamps, precision, verification flags and bounds. The experimental settings below are modeled. They have no operational or navigational meaning.

* **Exposure.** Split into four consecutive six-hour blocks of 60 readings each. Keep offsets 0, 10, 20, 30, 40, 50 and 59. Which one of the other 53 readings per block would most reduce uncertainty about time above sixteen equally weighted levels, 0 through 1,875 mm in 125 mm steps? Assume at most 80 mm change per six-minute tick. The maximum measured adjacent change was 72 mm. Only a piecewise-linear interpolation between recorded samples is known to satisfy the assumed continuous bound.
* **Outage.** Interpret the discrete run model as low water. Quantize heights to 150 mm bins, with a one-bin upward offset. Count consecutive ticks below 600 mm, meaning bins 0 through 4. Changes are limited to one bin per tick. For each of twenty nonoverlapping 12-tick blocks, provide only three rounded six-tick means starting at offsets 0, 3 and 6. The true sequence is withheld. NOAA supplies heights, not outages or the rounded reports.
* **Sumfork.** Compare the original CSV against a headerless export containing height and sigma with three decimal places, separated by semicolons. The fixed precision makes `1.397` ambiguous between 1.397 and 1397. Test both columns, both header assumptions, two encodings and two decimal conventions. Both inputs have sixteen potential questions. The sum is a checksum for assessing ambiguity, with no scientific interpretation.

## A trace from decoding Lighthouse measurements

[Archived stacks](profiles.json) record four CPython 3.14.5 operations on [the CNN fixture](../../scrapetwins/lighthouse/cnn.json). Read it as bytes or text, then serialize normally or with sorted keys. The [trace hook](https://docs.python.org/3/library/sys.html#sys.settrace) records calls and returns within Python's json modules, with a snapshot after each event while the stack is nonempty. Keep a line event when its zero-based position among recorded events is divisible by three, or by eight on the longer sorted-key path. Other line events are removed to fit the solver's bounded horizon. Regenerate on the same interpreter with `python3 inputs.py | cmp - profiles.json`.

One tick is one retained interpreter event. Native code time and wall time are excluded. The direct call graph and entry counts come from the full traces. Keep every third stack and ask which additional positions recover the hottest set of functions by top-frame ticks. Replay the policy on the hidden original and on every feasible history.

## Reproduce the comparisons

Use Python 3.13 or 3.14, NumPy 2.5.2, SciPy 1.18.1 and a C++17 compiler
on Linux or macOS. The ordinary input tests also work without third-party packages.
From this directory run

```sh
python3 -m unittest
python3 run.py --check
nice -n 10 python3 run.py --rounds 24 > trial.json
```

The [driver](run.py) builds a temporary shared library, checks it against
240 generated integer cases, maximum bounds and malformed inputs, then runs
all methods in the same Python process. Native library loading, input
projection, imports and reference checks are outside the timer. Thread
counts are limited to one. The [recorded run](macos-arm64.json) uses
CPython 3.14.5 on an ARM64 Mac. Timings are medians for the entire named
batch over 24 measured rounds after one warmup. Every runner permutation
appears equally often. All measured runs must produce matching answers.
The check-only command compares answers to the archive independent of time.

| Batch | Lab method | [Independent comparison](reference.py) |
|---|---:|---:|
| Two CSV questionnaires | conflict masks 0.130 ms | SciPy/HiGHS 0.850 ms |
| Four JSON tracing operations | bit-set planner 1.477 ms | tuple grouping 3.314 ms |
| Twenty rounded windows | merged states 5.519 ms | NumPy enumeration 46.856 ms |
| 212 possible readings | C++ 0.069 ms, Python sweep 0.502 ms | NumPy peaks 0.256 ms, all corners 0.769 ms |

**Why the exposure comparison changed.** In the [initial six rounds](initial-arm64.json)
the Python per-candidate method lost to vectorized NumPy, 1.597 versus 0.767 ms.
The revised Python sweep excludes levels with zero original ambiguity once
per gap. A stronger NumPy method then skips the shoulders of every tent.
Only a center can reduce the derivative at an interior rightmost maximum.
This beats the revised Python sweep. The [C++ kernel](../../exposure/integer.cpp)
combines both ideas, using exact bounded integers. The timer includes
Python conversion into native arrays and back to a list. Each implementation
returns every feasible interval, worst reply and gain scaled by slope.
Waveform reconstruction is separate. The original and final trials have
different runner orders and are kept separate.

**What each result means**

* The [CSV cost model](../../sumfork/) admits four valid pipelines for the original and sixteen for the reformatted data. A single record question costing two identifies the original sum. In the second case a header question plus a record question cost three. Both runners plan **after parsing**. The [HiGHS model](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html) puts a binary variable on each question, imposes separation constraints and encodes the cost, count and lexicographic tie breaks with integer weights. A zero relative gap and replay of each possible answer are required. The test also checks all 65,536 subsets per file.
* The [stack solver](../../stack_samples/) admits 81 histories on the byte-input path. Eight fixed observations or seven adaptive queries suffice. Both planners start from the same enumerated histories, agree on the full policy and replay it on all paths. The tuple baseline uses direct grouping, memoized recursion and early cutoff. Profiling and history generation are excluded. The experiment tests inference from existing observations, not sampling overhead.
* The [threshold solver](../../outage/) finds 349,945 compatible signals summed across separate windows. Both methods start from the same integer specifications. The Python solve also constructs witness paths. NumPy extends every surviving prefix by all legal steps, tests reports at window boundaries and computes runs from the last non-low position. Timing includes the full histogram and both extreme start sets, checked exactly across methods. The archived per-window columns are total, minimum, maximum and held-out run.
* The [water-height planner](../../exposure/) recommends offsets 15, 15, 45 and 15 in the four blocks. The archived entries list the offset followed by the original width, worst remaining width and width after adding the held-out reading. The uncertainty is in weighted six-minute ticks. No time is inferred between separate blocks.

These are custom exact baselines built on the named libraries for specific
inference problems. They establish neither a language-wide ranking nor
performance on other workloads.
