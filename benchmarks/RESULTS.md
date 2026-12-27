# Twenty experiments on observed inputs

Which of these results survives a stronger competitor? The most instructive
reversals came from [keeping a solver loaded](../roundpanel/field/RESIDENT.md),
[charging for delivery](../wirecaps/#what-if-the-receiver-installs-one-dictionary-for-the-entire-run)
and [pricing many decisions at once](../mergegrid/#protect-every-passing-pair-in-one-batch).

The tables report **median milliseconds per named batch** on one ARM64 Mac,
except where bytes are explicit. Each link gives the input or implementation,
and each section links to its source notes, measurements and limitations.
Compare within a row. Different runs have different sample sizes, timing
boundaries and opponents. There is no aggregate performance score.

* **Library** runs a separate general solver or algorithm through an adapter.
* **Independent** uses another implementation of the stated question, often
  written here with NumPy, zlib or Python's standard library. Some share
  input processing or verification code.
* **Ablation** turns off an optimization in this tool or changes its execution
  strategy. It measures the value of a change within the project.

## Storage

[Inputs, method details and raw samples](storage/). The Git history comes
from this repository. SQLite runs the transactions. LMDB supplies the
metadata pattern for a modeled crash experiment.

| Project and input | Method | Comparison | Type |
|---|---:|---|---|
| [Cutledger](../cutledger/), 96 revisions | Refresh written tables 1.369 | Read every image 4.207 | Ablation |
| [Query Rehearsal](../query_rehearsal/), 15 USGS panels | Mandatory rows 7.077 | Complement deletion 61.066, exact enumeration 1,361.518 | Independent and ablation |
| [Rollword](../rollword/), 252 SQLite routes | Fork database 12.429 | Rebuild seeds 58.382 | Ablation |
| [Save Recovery](../save_recovery/), four actual LMDB commits | Packed plans 0.309 | NumPy crash matrix 0.556 | Independent |
| [Suffixstate](../suffixstate/), three modeled CPython newline-reporting rules | Refinement 0.165 | automata-lib minimization 0.433 | Library |

Complement deletion reached the same reproduction sizes here. In general
it can stop at a local minimum. The decoder comparison concerns minimum tag
counts. The recovery model tests hypothetical flushes, with no conclusion
about the durability of a running database.

## Releases and numerical compatibility

[Package metadata, build revisions and packet data](releases/). FastAPI
and Starlette constraints come from PyPI. Withdrawal prices and offline
pin repair rules are hypothetical. The build uses a real C++ change and a
deliberately missing Make prerequisite.

| Project and input | Method | Comparison | Type |
|---|---:|---|---|
| [Mergegrid](../mergegrid/#protect-every-passing-pair-in-one-batch), 22 protected pairs with partner costs | Rectangle witnesses 0.02462 | Nested sets 0.02825, SciPy Dinic 0.13888 | Independent and library |
| [Buildbraid](../buildbraid/#branching-from-independent-starts), missing prerequisite | Reuse two independently built starts 1,177 | Rebuild starts 1,527 | Ablation |
| [Intenttags](../intenttags/), 11 pin policies | Direct certificates 0.370 | Full partition search 320.126 | Ablation |
| [Wirecaps](../wirecaps/#what-if-the-receiver-installs-one-dictionary-for-the-entire-run), 143 USGS messages, 48-byte cap | Shared subset 5,069 bytes | Best of 720 full orders 5,235 bytes | Independent |
| [Roundpanel](../roundpanel/field/RESIDENT.md), 32 NOAA years | Loaded C++ 1.390 | Batched NumPy 2.981, fresh C++ 4.442 | Independent and ablation |

Only the rectangle method also produces withdrawal lists in that timed comparison.
The [grouped price-only control](../mergegrid/#what-if-only-prices-matter)
beat the full planner. With equal price-only outputs, the new projection
beat it in 239 of 240 pairs across two policies. Wirecaps charges once for
the dictionary. On payload alone the full order wins, 4,627 to 4,664 bytes.
Two oversize frames remain unavoidable under the specified grammar on zlib 1.2.12.
Roundpanel's fresh executable lost 115 of 120 rounds to batched NumPy.
The loaded solver won all 120. Both process lifetime and transport changed.

## Timing

[Flight, browser and time-zone projections](timing/). Flight arrivals and
browser timestamps were observed. Choice rules, clock offsets, scheduling
and retry policies are models. Archived time-zone releases run locally.

| Project and input | Method | Comparison | Type |
|---|---:|---|---|
| [Connections](../connections/), 16 decisions from 161 flight arrivals | Direct board 0.830 | General game 4.001 | Ablation |
| [TZprobe](../tzprobe/), two calendar selections | Reuse overlapping dates 5.532 | Expand separately 14.095 | Ablation |
| [Join timing](../join_timing/), 472 adjacent request pairs | Difference bounds 19.669 | Full clock search 163.192 | Ablation |
| [Skewproof](../skewproof/), 448 retry schedules | FIFO cursors 7.010 | Heap event simulation 11.213 | Independent |
| [Watermarks](../watermarks/catalog/#unequal-chains-and-multiple-marks), 64 actions and earlier windows | Split Go counts 2.541 | Go cursor search 41.281 | Independent |

[Disjoint calendar series](timing/#two-cases-that-challenge-the-original-projections)
narrowed the gap to 12.165 versus 14.439 ms. Only one of the original 32
browser joins needed instrumentation, compared with 198 of the adjacent
pairs. The two Go algorithms share the parser and event model. A separate
exact integral checks 1,696 counts. The 64-action row includes two records
at risk. No record was at risk with the original three-hour boundaries.
In a [separate single-mark experiment](../watermarks/catalog/#count-the-schedules-that-miss-a-marker),
the C++ complement method lost the 12-row zero-risk scan, 6.16 versus
5.66 **nanoseconds**. Both skip counting there. An
[indexed version with conditional stores](../watermarks/catalog/#can-the-zero-risk-case-be-cheaper)
subsequently led both online methods on that scan and on a wider sweep.
All 952 cases took 3.301 µs per prepared batch versus 3.993 and 6.261 µs.
Either formula can build the same index. No reliable cold-start lead emerged.

## Measurements

[Gauge readings and Python traces](signals/) and [Lighthouse recordings](../scrapetwins/lighthouse/).
The measurements are real. Thresholds, hidden observations, restart policies
and allowed follow-up questions define the inference problems.

| Project and input | Method | Comparison | Type |
|---|---:|---|---|
| [Stack samples](../stack_samples/), four JSON operations | Bit sets 1.477 | Tuple grouping 3.314 | Independent |
| [Scrapetwins](../scrapetwins/lighthouse/), 16 percentile queries | Bucket bounds 0.130 | NumPy grid 0.250, threshold inversion 1.394 | Independent |
| [Sumfork](../sumfork/), two CSV questionnaires | Conflict masks 0.130 | SciPy HiGHS 0.850 | Library |
| [Exposure](../exposure/), 212 possible readings | Loaded C++ 0.069 | NumPy peaks 0.256, Python sweep 0.502 | Independent |
| [Outage](../outage/), 20 rounded windows | Merged states 5.519 | NumPy enumeration 46.856 | Independent |

Exposure's first Python method lost to NumPy. Even after the sweep improved,
NumPy's peak-only strategy was faster. The native method combines both
ideas with bounded integer arithmetic. It includes Python conversion.
For a different question on the same browser recordings,
[HiGHS and the threshold solver](../scrapetwins/lighthouse/) agreed on
a range of 162 to 416 slow requests. The hidden actual count was 298.

## Repeat the checks

Use a **full clone** for the Git history and historical build. The commands
below use the [benchmark environment](README.md#public-workloads), plus
LMDB 3.0.0, automata-lib 9.2.0, GNU Make, gzip and a POSIX shell. The
[Linux workflow](../.github/workflows/check.yml) installs pinned wheels.
Drivers use local inputs and run serially. Temporary builds are removed on
exit. The default demos do not need the optional libraries.

```sh
nice -n 10 python3 benchmarks/toolchain.py
nice -n 10 python3 benchmarks/public_workloads.py
nice -n 10 python3 benchmarks/replay.py
```

Use `--suite storage`, `--suite releases`, `--suite timing` or `--suite signals`
with the last command for one of the four additional groups. These commands
check results, including selected archived answers and independent controls.
They impose no elapsed-time target. Use the individual reports to regenerate
the full timing trials. Public data projections can be regenerated separately
using the documented sources.
