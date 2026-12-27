# Counting work, measuring time

The timings below come from running both implementations on the **same medium input**. Larger examples are checked separately for exact answers and state counts. No time ratio is extrapolated to a case the reference cannot run.

From the repository root, with Python 3.11+, Go 1.22+ and a C++17 compiler on macOS or Linux, run

```sh
python3 benchmarks/toolchain.py
python3 benchmarks/measure.py --repeats 8 > results.json
```

Both commands build into a temporary directory and run serially. Set `CXX` to an alternate compiler executable if necessary. The Go build uses the local toolchain with module downloads disabled. No packages or credentials are required. For routine use the [twenty Python demos](../README.md) work without either compiler.

## Paired measurements

[Recorded samples](macos-arm64.json) on one Apple M6 Mac, arm64, Python 3.14.5, Go 1.27.1, Apple Clang 21.0.0. Times in milliseconds. Each entry shows the median and the full range of eight trials.

| Medium case | Exhaustive Python | Alternative | Ratio of medians |
|---|---:|---:|---:|
| [15,625 possible monitoring histories](../scrapetwins/medium.json) | 205.40 (201.03–262.55) | 27.89 (26.98–29.51) in Python | 7.36× |
| [25,200 legal delivery orders](../watermarks/engine/medium.json) | 150.56 (148.47–167.40) | 3.10 (2.37–3.56) in Go | 48.61× |

[The harness](measure.py) launches new processes. It times startup, input, computation, JSON encoding and pipe transfer using a monotonic clock. Compilation, the first warmup pair, parsing by the parent process and verification are excluded. The first program alternates each trial. Go runs with `GOMAXPROCS=1`. Python hash seeding is fixed. The measurements reflect the entire command including local OS scheduling. The Go comparison changes both algorithm and language. It cannot isolate the effect of the language alone. No timing threshold gates CI.

* **Monitoring.** Every measured report must equal the full exhaustive result, including the selected monitoring budgets, deletion witnesses and lexicographic tie breaks.
* **Delivery.** The engines can choose different valid witness orders. Compare totals, lossless counts, the distribution of joint outputs, window bounds, candidate-plan classifications, winning fences, cost and retained schedule count. [The differential check](../watermarks/engine/crosscheck.py) separately replays paths through Python.
* **Floating point.** No speed ratio is reported. The native engine counts compatible trees and reconstructs one while the small Python tool lists all compatible trees and designs another measurement. The output contracts differ.

## What the larger fixtures establish

| Fixture | Space represented | Work recorded | Independent check |
|---|---:|---:|---|
| [Four streams of twelve events](../watermarks/engine/stress.json) | 235,809,301,462,142,612,780,721,600 orders | 352,478 merged states, 20,163 in the largest layer | Multinomial total. By symmetry exactly one quarter lose no records. |
| [Two rows, 37 operands](../roundpanel/stress.json) | 11,959,798,385,860,453,492 ordered trees | 46,291 interval signatures, 689,928 child pairs | Catalan total. An [integer-only calculation](integer_oracle.py) confirms exactly 442,367,799,377,597,853 compatible trees. |
| [48 observation ticks](../scrapetwins/stress.json) | 5⁴⁸ request histories | 490 histograms, 75,979 attempted joins | Replay all returned counterexamples. Removing any of the four additions breaks identifiability. |

These counts represent classes of equivalent histories. The solvers never materialize every member of these large spaces. The integer verifier uses the same interval decomposition with separate arithmetic, so the differential suite also compares against explicit small-tree enumeration. The monitoring solver relies on its [increment decomposition](../scrapetwins/README.md#why-the-compression-is-exact) and bounded differential checks. An independent exhaustive pass over 5⁴⁸ histories is infeasible.

Each solver has explicit search limits and fails when they are exceeded. Data with few equivalent states can still grow exponentially. Read large JSON counts with an arbitrary-precision integer parser.
