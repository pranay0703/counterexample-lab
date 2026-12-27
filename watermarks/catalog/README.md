# Late records in a public earthquake catalog

A catalog's latest revision order and the order in which events occurred need not agree. Suppose a downstream consumer closes earlier windows after its first delivery from each network. Which records could it drop?

The [recorded results](macos-arm64.json) cover **eight network triples, 277,200 labeled orders and 72 record-by-scenario counts**. All three implementations agreed exactly. In the Alaska, Southern California and Hawaii triple, record `hv74581647` fell behind the watermark in 30,450 of 34,650 orders. Those counts describe the model. They are neither observed drops nor estimated probabilities.

## Reproduce

From this directory, use Python 3.11+, Go 1.22+, a C++17 compiler and [NetworkX](https://networkx.org/) for the optional comparison. No additional packages are required by the Go engine or the projection tests.

```sh
python3 -m unittest
python3 compare.py --repeats 3 > results.json
```

The benchmark uses local files, builds into a temporary folder and checks every count on every call. Versions used are in the report. To isolate the optional dependency with the same version, a temporary Python environment works.

```sh
envdir=$(mktemp -d)
python3 -m venv "$envdir"
"$envdir/bin/python" -m pip install networkx==3.6.1
"$envdir/bin/python" compare.py --repeats 3
```

## Observed data and modeled delivery

The [frozen projection](2025-01-01.csv) retains only network, event ID, origin time and latest update time from the [USGS ANSS Comprehensive Earthquake Catalog](https://earthquake.usgs.gov/data/comcat/). The [query](https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=2025-01-01&endtime=2025-01-02&minmagnitude=2&orderby=time-asc) returned 150 records for January 1, 2025 UTC, magnitude at least 2. One non-earthquake entry was excluded. The projection contains 149 events. [USGS field definitions](https://earthquake.usgs.gov/data/comcat/data-eventterms.php) distinguish origin time from latest modification. Credit goes to the USGS and contributing seismic networks. This derived benchmark is unaffiliated with them. See [USGS credit guidance](https://www.usgs.gov/information-policies-and-instructions/acknowledging-or-crediting-usgs).

To project a fresh response, run `python3 cases.py downloaded.csv local.csv`. The catalog is revised over time, so compare it to the frozen projection before using it as a replacement. Its SHA-256 is `6a3ec281e6efb018a4cdae59493efa188b100991c0f215d5021b77b4b11a9272`.

[The selection rule](cases.py) takes every network with at least three earthquakes and its first three records in ascending (latest update, ID) order. Eight networks qualify, for 24 distinct selected records. In alphabetical order form every consecutive triple with circular wraparound. Each network participates three times. Origin times become whole seconds since UTC midnight.

The catalog supplies **no ingestion trace, delivery ties or watermarks**. The downstream experiment assumes one independent producer per network in revision order. Each producer sends the first record, a synthetic watermark at the start of that record's four-hour window, then the remaining records. No cross-network dependencies or extra fences are imposed. The watermark is the minimum of the three marks. The experiment varies interleavings, preserving each producer's local order. Each case therefore has 12! / (4!)³ = 34,650 schedules. This is a bounded replay of real timestamps, not a production streaming throughput benchmark.

## Matched task and timings

The common output is total schedule count and the exact number dropping each data ID. The alternatives are independent compositions of open-source algorithms with problem-specific logic. Neither library offers this complete domain query directly.

| Method | Median for eight cases | Range |
|---|---:|---:|
| [Go prefix/suffix dynamic program](../engine/#which-individual-record-is-at-risk) | 20.42 ms | 19.28–21.88 ms |
| [C++17 permutation baseline](permutations.cpp) using [libc++](https://github.com/llvm/llvm-project/blob/main/libcxx/include/__algorithm/next_permutation.h) | 15.43 ms | 14.88–15.98 ms |
| [NetworkX all_topological_sorts](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.dag.all_topological_sorts.html) with a specialized Python late-record scan | 1,423.94 ms | 1,409.42–1,448.04 ms |

On this Mac the specialized C++ enumerator was fastest. It enumerates distinct permutations of the producer labels and counts eligible late records after the final mark. NetworkX instead generates all topological sorts of the three chains. Its Python adapter scans each order backwards until the last mark. Both shortcuts exploit this exact workload shape. The Go program handles general dependencies, multiple updates, idleness and resumption as well.

Each of three measured rounds rotated the first runner, after one unmeasured warmup round. Input projection, materializing files, imports, Go compilation and C++ compilation (`-O3`) were excluded. The Python driver stayed resident for NetworkX, including graph construction and counting. For each case it launched a fresh native process, including startup, reading inputs, output capture and parsing. Go received JSON with IDs and C++ received compact precomputed window ends over stdin. Go used `GOMAXPROCS=1`. These end-to-end adapter differences especially affect the short cases. Only the measurements on the recorded setup are supported. No language ranking or advantage over a production stream processor follows.

### When does enumeration start to cost more?

Run `nice -n 10 python3 crossover.py > sweep.json` to reproduce a separate [length sweep](crossover-macos-arm64.json). Fix the first alphabetical triple (AK, CI, HV) and extend the prefix of each network’s events sorted by latest modification time, keeping the same one-mark rule. The C++ baseline now dispatches to a fixed-size specialization per length. The eight-case measurements above predate this generalization.

| Data rows per network | Legal orders | Go states | Go median | C++ median |
|---:|---:|---:|---:|---:|
| 1 | 90 | 27 | 3.44 ms | 3.44 ms |
| 2 | 1,680 | 64 | 4.58 ms | 3.08 ms |
| 3 | 34,650 | 125 | 3.62 ms | 3.28 ms |
| 4 | 756,756 | 216 | 4.13 ms | 15.43 ms |
| 5 | 17,153,136 | 343 | 4.73 ms | 281.41 ms |

Each cell summarizes four fresh processes after one warmup, alternating order at each length. Time covers launch through output capture. The driver decodes and checks all counts outside this timer. The one-row case includes meaningful work but gives a sense of fixed startup and I/O costs. At three rows the observed ranges overlap. At four rows every C++ sample exceeded every Go sample. No startup correction is subtracted. This measures fresh processes on a warmed machine, with no attempt to evict file caches.

For chains of length L including the mark, this workload has (3L)! / (L!)³ legal orders. The Go solver visits just (L+1)³ cursor triples because the cursors determine every other component of the state here. Arbitrary idle and resume patterns need not share this property. From three through five data rows, only two Hawaii events ever drop. The increasing number of possible orders drives the extra enumeration work. Python enumeration is omitted from this sweep.

There is also a faster mathematical shortcut for these particular inputs. An eligible record at zero-based position i after its own mark drops exactly when the other two streams have each taken at least two steps. Sum over their prefix lengths j and k from 2 through L. For every pair multiply the number of shuffles of lengths (i, j, k) by the shuffles of (L−1−i, L−j, L−k). The [independent count tests](test_cases.py) apply this formula to all 72 original and 45 sweep counts. This shortcut exploits the absence of extra order constraints and changing marks. The table compares general dynamic programming with native enumeration, and establishes no lower bound on the cost of this restricted query.

### A stronger baseline for this exact shape

The [native formula](formula.cpp) implements the shortcut using integer factorials and reuses counts across all three equal-length chains. Run `nice -n 10 python3 crossover.py --formula > native.json`. This [separate experiment](formula-macos-arm64.json) repeats both earlier runners alongside the formula. Each of six measured rounds uses a different permutation of the three runners, following one warmup. Both C++ programs use the same compiler flags, stdin layout, output format and timing boundary. The driver requires identical totals and record counts on every invocation.

| Data rows per network | Native formula | Go state search | Native enumeration |
|---:|---:|---:|---:|
| 1 | 2.24 ms | 2.71 ms | 1.90 ms |
| 2 | 1.58 ms | 2.31 ms | 1.57 ms |
| 3 | 1.60 ms | 2.57 ms | 2.10 ms |
| 4 | 1.88 ms | 3.00 ms | 11.93 ms |
| 5 | 2.34 ms | 2.88 ms | 227.19 ms |

At five rows the formula has the lowest measured median. Its cost is close to process startup. For this query alone the formula is the simpler choice. A second mark or a dependency between streams breaks its assumptions. Compare within a table because the launch costs varied between experiments.

## Count the schedules that miss a marker

For three independent producers with one mark after the first data item,
consider an eligible late record. The earlier formula adds cases where
both other producers have already sent their marks. Instead subtract the
ways either has sent zero or one items, then add back the overlap. When
counting a single absent marker, project onto two chains and interleave
the third arbitrarily. This takes two single-chain terms and four joint
terms per position regardless of length. Both methods skip positions with
no eligible records and share each position count across producers.

The header-only [C++17 implementation](one_mark.hpp) accepts
`single_mark::Streams` with equal data counts from 1 to 13, three marks
and three rows of window ends. Call `single_mark::losses(streams)`. End
at or before the minimum mark means late if all marks have arrived.
Schedule counts fit unsigned 64-bit integers through 13 records plus a
mark per chain. Use the [Go engine](../engine/) for extra ordering
constraints, different chain lengths, multiple marks or idle periods.
The specialization is separate from the general Go search.

```sh
python3 race.py --check
python3 race.py --hourly --check
nice -n 10 python3 race.py
nice -n 10 python3 race.py --hourly
```

The [harness](race.cpp) gives both algorithms the same binomial triangle,
branch skipping, inputs, return layout, compiler and process protocol. The
positive baseline exchanges factorial division for binomial products and
supports the same larger input range. Neither caches per-workload results.
The two check commands replay the archive and exercise every possible late
position on all thirteen chain lengths.

| Data rows per network | Resident complement, ns | Resident positive, ns | Cold complement, ms | Cold positive, ms |
|---|---:|---:|---:|---:|
| Original eight triples combined | 35.07 | 48.88 | 1.743 | 1.723 |
| AK, CI, HV · 1 | 3.86 | 3.88 | 1.419 | 1.416 |
| AK, CI, HV · 2 | 4.37 | 5.73 | 1.371 | 1.410 |
| AK, CI, HV · 3 | 6.19 | 13.41 | 1.369 | 1.383 |
| AK, CI, HV · 4 | 6.73 | 16.42 | 1.384 | 1.373 |
| AK, CI, HV · 5 | 6.87 | 22.88 | 1.366 | 1.418 |
| AK, CI, US · 12 | 6.16 | 5.66 | 1.339 | 1.370 |
| AK, CI, US · 12 at hourly resolution | 7.42 | 46.56 | 1.576 | 1.564 |

[Four-hour results](race-arm64.json) include every previous length and
the only three networks with twelve records each. Their four-hour case
has **zero** records eligible for loss, so neither method computes any
race counts. A [separate hour-window sensitivity test](hourly-arm64.json)
retains the same events, rounds each first-event mark to the hour and
exposes one eligible record among 84,478,098,072,862,400 schedules.

These are medians over 16 alternating pairs after one warmup pair.
Resident time averages a loop over the same prepared batch, with
100,000 calls per sample through a volatile function pointer, or 12,500 complete eight-case batches when measuring the original corpus. Cold time
includes one fresh process, input, formatting and output capture per
batch. Both exclude compilation and projecting the USGS records.
Startup dominates cold times. The small differences there do not support
a dependable speed ranking. A resident win over the positive formula
does not imply any improvement to the general-purpose Go executable.

## Independent check for moving marks

Build the [Go engine](../engine/) and compare its per-record counts with
an [exact order-statistic integral](order_statistics.py). From this directory run

```sh
build=$(mktemp -d)
(cd ../engine && GOMAXPROCS=1 go build -p=1 -o "$build/window" .)
python3 order_statistics.py --engine "$build/window"
```

The checker uses all 24 assignments of two, three, four and five records
to AK, CI, HV and PR, plus each of the four equal lengths. A separate
case uses eight records each from AK, CI, US and TX. Each producer sends
a running maximum event-time mark after every record. Repeat with marks
rounded down to a window boundary and with three- and four-hour windows.
That gives 116 independent-stream cases, 1,696 record counts and 290
positive counts. In eight cases the total order count exceeds 64 bits.

Give each chain independent uniform times on [0,1] and sort them within
that chain. Every legal interleaving has equal probability. Conditional
on a tagged delivery at time x, a different chain has reached its first
sufficient mark exactly when its number of times below x reaches the
mark's position. Multiply those binomial tail polynomials, after checking
that the tagged chain already closed the window. The delivery at position
i + 1 in a chain of n actions has kth moment C(i + k, k) / C(n + k, k).
Integrate each monomial as an exact rational and multiply by the number
of schedules. This avoids the engine's prefix/suffix dynamic program.
The artificial times are a counting device, with no claim about real
network delays. This argument requires continuously active independent
chains and monotone marks. It is outside its domain for idle intervals
or cross-producer dependencies.

## Unequal chains and multiple marks

```sh
python3 marginals.py --check
nice -n 10 python3 marginals.py
```

The [Go split recurrence](../engine/README.md#counting-around-one-delivery)
handles multi-mark streams and uneven producer lengths. The control is the
original Go cursor search. Both return exact schedule counts and a count
for every record. The driver also compares both with an
[independent integration over event ranks](order_statistics.py). These
workloads use catalog timestamps. The producer schedules, watermark policies
and window boundaries are modeled.

| [Paired run](marginals-batch-arm64.json) | Records with possible loss | Split ms | Cursor ms | Split faster |
|---|---:|---:|---:|---:|
| Eight triples, eight launches | 8/72 | 15.932 | 16.361 | 12/16 |
| Eight triples, one launch | 8/72 | 2.116 | 2.477 | 16/16 |
| Five per chain | 2/15 | 2.039 | 2.160 | 13/16 |
| Four unequal chains | 3/14 | 2.103 | 3.282 | 16/16 |
| 64 actions, three-hour windows | 0/32 | 2.425 | 40.119 | 16/16 |
| Same actions, earlier boundaries | 2/32 | 2.541 | 41.281 | 16/16 |

Each median includes process startup, reading the files and capturing JSON.
The parent parses and compares reports outside the clock. One discarded
warmup precedes 16 alternating rounds with one Go scheduler thread. File
contents may be cached. The early boundaries are a sensitivity check
because the regular 64-action case admits a zero answer for every record.

The small eight-launch difference is unstable. The [first trial](marginals-arm64.json)
favored splitting, but a [repeat](marginals-replay-arm64.json) gave 17.110 ms
for splitting and 17.065 ms for cursor search. Sharing startup between all
eight inputs helped both methods. Compare columns within one run only.

## Can the zero-risk case be cheaper?

With at most 13 records per chain, the number of schedules that would drop
an eligible record depends only on chain length and position. The
[header](one_mark.hpp) now also exposes `single_mark::indexed(streams)`.
It uses a 1,456-byte rectangular table computed at compile time. The first
entry in each row holds the total orders. A [compile-time check](race.cpp)
reconstructs every one of the 78 nontrivial multiplicities by the positive
sum. Either formula produces the same table. Eligibility still depends
on the caller's timestamps and marks.

During development, writing every output slot in the active prefix and
scanning full-width arrays both lost the twelve-row zero-risk case.
The final implementation zero-initializes the result and stores only
eligible positions. When no position qualifies, the scan and generated
machine code dominate. A lookup offers no intrinsic benefit there.

| [New paired run](indexed-arm64.json), ns per prepared batch | Indexed | Online complement | Online positive |
|---|---:|---:|---:|
| Original eight triples | 28.655 | 34.723 | 49.013 |
| One row each | 3.310 | 3.899 | 3.902 |
| Two | 3.611 | 4.469 | 5.690 |
| Three | 3.795 | 5.974 | 13.795 |
| Four | 3.977 | 6.666 | 16.317 |
| Five | 4.067 | 6.819 | 22.901 |
| Twelve, no eligible records | 5.375 | 5.809 | 5.628 |
| Twelve, hourly windows | 5.374 | 7.292 | 45.621 |
| All 952 projected cases together | 3,301.150 | 3,992.619 | 6,260.556 |

The [sweep](indexed.py) uses every unordered network triple for every
common prefix length from 1 through 13 with enough observations, once with
four-hour windows and once with hourly windows. Only two networks reach
13, so the largest observed triple has 12 records each. Shuffle once with
seed 20250101. Across these overlapping projections 418 of 7,758 record
occurrences can be late. The independent order-statistic calculation checks
every count before timing. These are projections of one day of data.

The driver rotates through all six runner orders four times after a warmup.
Each timed sample repeats the prepared batch `floor(500000 / cases)` times
through a volatile function pointer. The indexed path led both online
methods in all 24 sweep rounds. The zero-risk margin was small, with 23
wins against the complement and 20 against the positive sum. This measures
resident execution on one machine. Parsing, projection, process startup
and compilation are excluded. It measures the implementation choices
together, including conditional stores and indexing. An equally indexed
positive sum has the same runtime algorithm.

```sh
python3 indexed.py --check
nice -n 10 python3 indexed.py
```
