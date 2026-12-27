# Thirty-two years, twelve addition trees that fit NumPy

[Follow-up on both panel sizes](RESIDENT.md) measures the effect of process startup against preallocated and batched NumPy controls. The command-line lead reversed on review.

A perfectly rounded answer can be impossible for a particular arithmetic model. In the [recorded run](macos-arm64.json), Python's `math.fsum` agreed with the correctly rounded result for every year. Still, **no fixed ordered binary addition tree** explains those 32 outputs. NumPy differed from correct rounding in four years, yet twelve trees explain every one of its outputs. Accuracy and compatibility are separate questions.

## Workload

Each vector contains NOAA’s twelve published monthly mean CO₂ values at Mauna Loa, January through December. We use every calendar year from 1990 to 2021 inclusive, before the 2022 station interruption. All 384 monthly entries have observed days and nonnegative standard deviations. The workload is the summation step of an unweighted annual average, omitting division to avoid a second rounding. This models a numeric operation on real measurements, not the official annual product or a scientific analysis.

The source is [Trends in Atmospheric Carbon Dioxide](https://gml.noaa.gov/ccgg/trends/data.html), credited to Dr. Xin Lan, NOAA/GML and Dr. Ralph Keeling, Scripps Institution of Oceanography. NOAA’s [dataset metadata](https://erddap.gml.noaa.gov/erddap/info/greenhouse_gases_co2_trends_monthly_mlo/index.html) provides the CC0-1.0 public-domain dedication and citation. The local [CSV](mauna_loa.csv) preserves the published decimal values, reshaped by calendar year. The source file header dated 16 December 2026 had SHA-256 `6b9fb4b215dfc1b83c5248c37c2b6b2d87728600bbd920aaee7bc67b144a52a6`. NOAA revises the live file. The extractor checks the **selected data**, so newer months alone do not invalidate it.

## Results on one ARM64 Mac

Each reducer received the same twelve binary64 values in month order. NumPy and PyTorch used contiguous arrays or tensors. The two Python reducers consumed lists. The reference rounded the exact rational sum of **binary64 inputs** once, using Python’s `Fraction`. A correct result here means equality with that reference. Every observed discrepancy was one unit in the last place. The differences are tiny compared with the source precision.

| Reducer | Years correctly rounded | Matching trees in each consecutive eight-year group | All 32 years | First year ruling out all survivors |
|---|---:|---|---:|---|
| [NumPy 2.5.2 sum](https://numpy.org/doc/stable/reference/generated/numpy.sum.html) | 28/32 | 8,275 · 6,683 · 740 · 3,531 | 12 | — |
| CPython 3.14.5 sum | 32/32 | 8,275 · 8,535 · 2,576 · 793 | 0 | 2020 |
| [CPython 3.14.5 math.fsum](https://docs.python.org/3/library/math.html#math.fsum) | 32/32 | 8,275 · 8,535 · 2,576 · 793 | 0 | 2020 |
| [PyTorch 2.13.0 sum](https://docs.pytorch.org/docs/stable/generated/torch.sum.html), CPU | 22/32 | 539 · 285 · 129 · 3,476 | 0 | 2005 |

The separate groups start in 1990, 1998, 2006 and 2014. Each group fits a common tree for every reducer individually. Jointly constraining all 32 years exposes the incompatibilities. The first disagreement depends on row order. A nonzero count establishes compatibility, without identifying the actual implementation. Vectorized, compensated, reordered and higher precision reductions can fall outside the model. This experiment does not establish a library defect or general ranking. [FPRev](https://arxiv.org/abs/2411.00442) addresses active identification with chosen probes. Here the inputs are fixed observations.

## Comparing attribution methods

The C++ solver was **slower** than the vectorized exhaustive baseline on both shapes in this workload. The baseline uses NumPy’s broadcast `add` to construct all 58,786 ordered trees for each row. Our [benchmark driver](experiment.py) supplies the enumeration and tree indexing. This is an independent implementation built with NumPy, not a NumPy-provided tree solver. Both methods return all prefix counts and reconstruct and replay a matching witness when one exists. Every count must agree.

| Experiment | NumPy enumeration | C++ interval solver via Python |
|---|---:|---:|
| Four eight-year panels together | 11.11 ms | 23.07 ms |
| One 32-year panel | 11.24 ms | 25.42 ms |

These are medians of eight paired trials per shape after one discarded warmup pair, alternating method order. The measurement covers tree attribution for all four sets of sums. Input loading, library reduction calls, compilation and comparison of reports are outside the timer. NumPy runs in process. The C++ path includes one process launch, serialization, adapter verification and parsing per panel. The native engine also computes distinct signature statistics. These are deployment-path timings, not a language comparison. The C++ solver remains useful when the tree set is too large to materialize, for example the [37-column fixture](../README.md#count-larger-panels-with-c17).

## Reproduce

From the `roundpanel` directory, the included archive and standard library are enough for replay. The final live comparison command needs NumPy, with PyTorch optional. Omit `--torch` to run the other three reducers. Kernel outputs may vary across library versions and hardware.

```sh
build=$(mktemp -d)
c++ -std=c++17 -Wall -Wextra -Werror -O2 -fno-fast-math native/count.cpp -o "$build/count"
python3 native/differential.py --engine "$build/count"
python3 -m unittest test_field
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
nice -n 10 python3 field/experiment.py --engine "$build/count" --torch --repeats 8
```

The reference run used Apple Clang 21 with the flags above. [Raw data](macos-arm64.json) include each observed sum in binary64 hexadecimal, every prefix count, library versions and all timing samples. The optional source check downloads only the NOAA CSV.

```sh
curl -fsSL --max-filesize 1000000 https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.csv -o "$build/source.csv"
python3 field/station.py "$build/source.csv" | cmp - field/mauna_loa.csv
```

## Process reuse and two-year windows

A [follow-up run](scale-arm64.json) rotated the first method over twelve trials after one discarded warmup. The four annual panels use the same archived outputs as above. The new C++ adapter runs all panels in a single child process. Both adapters still serialize inputs and independently replay witnesses. The NumPy baseline checks all prefix counts. The two native paths must agree on every field including witnesses.

| Workload | C++ separate launches | C++ shared launch | NumPy enumeration |
|---|---:|---:|---:|
| 4 panels of 8 years × 12 months | 13.62 ms | 7.04 ms | 10.48 ms |
| 8 panels of 2 periods × 24 months | 23.03 ms | 10.71 ms | omitted |

The earlier annual run measured 23.07 ms for separate launches. This variability is why the comparison uses within-run medians. Reusing a process helped on these groups. A single 32-year panel already used one launch. These trials do not address its higher cost.

Each longer panel covers four consecutive years, starting in 1990, 1994, …, 2018. It asks for one tree that explains **both** non-overlapping 24-month sums for a given reducer. Each panel has 343,059,613,650 possible trees. An explicit table of just the final binary64 values for both rows would use about 5.49 TB. We skipped materializing it. The interval solver instead retained 2,220–2,992 distinct interval signatures per panel. This reduction depends on the values and row count. Attempting the first six 24-month periods together exceeded the 100,000-state cap.

For 1990–93, 51,978,852,266 trees fit the two NumPy sums, while 108,505,296,211 fit the two `math.fsum` results. A separate [integer implementation](../../benchmarks/integer_oracle.py) checked the totals, distinct final signatures and matching counts of both reducers across all eight panels. It scales the observed binary64 inputs by 2⁴⁴, yielding exact positive integers, then rounds each addition to 53 significant bits with ties to even. The scale is a power of two, so it only shifts the exponent. All possible intermediate magnitudes stay far from overflow and underflow. This verifies the arithmetic independently but shares the interval decomposition. Oracle verification and live reduction are untimed.

Run `nice -n 10 python3 field/scale.py --engine "$build/count" --repeats 12` with NumPy installed, using the same compiler and thread settings as above.

## How many of those years do we actually need?

For the archived PyTorch outputs, just **1990, 1991, 2003 and 2005**
rule out every fixed ordered tree. Thirteen four-year subsets suffice.
Only 1991 and 2005 occur in all thirteen. The test is stricter for NumPy
because it must preserve exactly the same twelve trees by identity.

| Archived reducer | Smallest number of years | Equally small subsets | Years present in every minimum | Surviving trees |
|---|---:|---:|---:|---:|
| NumPy sum | 15 | 7 | 12 | 12 |
| CPython sum | 8 | 2 | 7 | 0 |
| math.fsum | 8 | 2 | 7 | 0 |
| PyTorch sum | 4 | 13 | 2 | 0 |

From this directory run `python3 distill.py --summary` with NumPy.
Omit `--summary` to list every tied subset and see what goes wrong
when you remove any year from the lexicographically first one.
For each deletion the program returns the number of newly admitted trees,
one tree in postfix notation, and its prediction and the observation in
binary64 hexadecimal. It evaluates each example again using scalar arithmetic.

The [search](distill.py) assigns each tree a 32-bit mask of years it gets
wrong. Keep every zero-mask tree. Every other tree must be excluded by
at least one retained year. Discard duplicate masks and masks containing
a smaller nonempty mask, then branch on the years of one unresolved mask.
Each branch removes every mask the chosen year covers. Memoization reuses
the resulting smaller searches. The solver keeps all equally short answers
and checks each against **all 58,786 masks**. This search is exponential in
general. Its scope here is the frozen 32-year archive.

The [independent audit](../../benchmarks/check_panels.py) enumerates scalar
Python additions in reverse split order, builds a binary covering program
from every distinct nonempty disagreement set, and asks HiGHS to prove the
optimum with a zero relative gap. It checks each submitted solution by tree
identity and recounts the trees admitted by each deletion. The integer
program establishes the minimum size. The recursive search enumerates ties.

```sh
python3 distill.py | python3 ../../benchmarks/check_panels.py
```

## Revisiting the 32-year loss

The first C++ implementation spent 25.42 ms on a single panel. Sharing
launches across panels cannot help that query. The new [rank
solver](../native/ranks.hpp) spends space on one array of explicit subtree
values, then discards that row after compacting the four remaining lists
of tree ranks. The design targets short reductions across many rows.

The [follow-up trial](rank_trial.py) uses the archived binary64 outputs
for all four reducers on the same 32 years. It adds a stronger NumPy
baseline that filters a shrinking array of ranks to avoid processing
already rejected trees in later comparisons. All methods reproduce every
prefix count. The rank solver and both NumPy implementations also return
the same first witness by rank. Each method checks its own witness.

| Method | Median, ms | Range, ms |
|---|---:|---:|
| C++ interval map | 20.124 | 19.233–22.688 |
| NumPy cumulative masks | 10.878 | 8.621–11.837 |
| NumPy shrinking rank list | 5.381 | 3.174–6.061 |
| C++ streaming ranks | 4.486 | 3.668–4.950 |

Each of 24 measured rounds uses a different permutation of all four methods
after one unmeasured warmup. C++ ranks finished ahead of the original
NumPy baseline in 24 rounds and ahead of filtered NumPy in 16. The faster
NumPy method has overlapping timings. The two C++ commands run in fresh
subprocesses, paying for startup and serialization. NumPy remains in the
driver. Constructing the observations, imports, compilation and comparing
reports happen outside the timer. The interval command alone reports
distinct signature counts. All comparisons include tree evaluation,
prefix counts and replay of one witness where available.

[Raw samples](ranks-arm64.json) were collected on the same Apple Silicon
Mac using Apple Clang 21 with the build flags from the reproduction section.
Use those thread settings and run from the roundpanel directory.

```sh
nice -n 10 python3 field/rank_trial.py --engine "$build/count"
```
