# Flight schedules, browser timing and changing calendars

## Rebuild the public observations

`python3 derive.py` verifies the [local projection](observations.json) against
the immutable inputs below. It needs curl and about 11 MB of downloads. Supply
`--source DIR` for an offline directory containing `nyc.tgz`, `amp.gz`,
`cnn.gz`, `intercom-widget.gz` and `video-embed.gz`. No software from the
archives is executed. All benchmark commands use only local data.

* [US Bureau of Transportation Statistics flight records](https://nycflights13.tidyverse.org/reference/flights.html)
  via [nycflights13 0.0.3](https://pypi.org/project/nycflights13/0.0.3/) (CC0).
  For each seven-day period beginning January 1, 8, 15 and 22 of 2013, keep
  every JFK–LAX flight with a scheduled departure before noon, the same
  carrier, flight number and scheduled departure minute on all seven days,
  and a recorded arrival delay each day. Each row contains the ID,
  scheduled departure and seven actual arrival minutes in New York time.
  Convert the LAX schedule to Eastern time with the January three-hour
  offset and add the observed delay. There are 161 completed flights.
* [GoogleChrome Lighthouse](https://github.com/GoogleChrome/lighthouse/tree/f4d6ae061d5d8110794ab450d1e9957be8b9edea/core/test/fixtures/artifacts)
  (modified timing projection, [Apache 2.0](../../tzprobe/fixtures/LICENSE_APACHE)).
  The four captures are the [same source logs](../../scrapetwins/lighthouse/)
  as the histogram experiment. Keep 945 completed HTTP(S) intervals,
  relative to each capture's earliest successful request, sorted by start
  then finish. Round each endpoint to the nearest millisecond, ties upward.
  A redirect replaces the previous start and a failure removes that request.
  Original IDs, URLs, content and headers are omitted. These are recorded
  page-loads. Clocks, barriers, queues and rate limits below are models.

## Compare full outputs

From this directory, run `python3 -m unittest` or
`nice -n 10 python3 compare.py --rounds 12`. Only Python 3.11+ is needed.
The [archive](macos-arm64.json) contains median and raw wall times in
nanoseconds on one ARM64 Mac, CPython 3.14.5. Each entry below is the
median in milliseconds for the **entire** workload, following one warmup
per method. Every pair alternates order. Input construction precedes
timing. All report fields, including ties and witnesses, must agree in
every trial. Only the retry calendar is a separately implemented timed
algorithm. The other three controls use the same underlying solver with
the optimization disabled. These are within-program comparisons and
give no ranking against general transport or observability products.

| Workload | Method | ms | Control | ms |
|---|---|---:|---|---:|
| 16 [flight decisions](../../connections/) | Direct board | 0.830 | General decision game | 4.001 |
| 2 [release fingerprints](../../tzprobe/) | Overlap and separation reuse | 5.532 | Independent expansion and all subsets by size | 14.095 |
| 32 [two-clock joins](../../join_timing/) | Difference bounds | 1.221 | Cartesian clock search | 10.821 |
| 7 [release streams](../../skewproof/) | Two cursors | 7.010 | Python heapq event calendar | 11.213 |

### What was observed and what was modeled

**Connections.** For each of the four flight panels, consider a commitment
at 07:00, 08:00, 09:00 or 10:00. Each of the seven historical days is a
possible world. Use the published scheduled departure as the decision
boundary, without bulletins or availability changes. The question is
which service minimizes the worst difference from the fastest available
arrival on that same day. Regret ranged from zero to 46 minutes. A
separate test directly prices every pair of flights on each day. There
is no inference about present-day performance or boarding feasibility.

**TZprobe.** Use the 16 archived [IANA files](../../tzprobe/fixtures/NOTICE)
and four original local times. For each, add invitations starting one,
two and three weeks earlier. Each lasts 52 weeks, totaling 3,328 local
conversions per selection before reuse. Test both normal and single-loss
identification. Three invitations suffice normally, six if one may go
missing. Both methods read TZif files during each call, with no persistent
cache. These high-overlap invitations exercise reuse deliberately.

**Join timing.** Within each capture, group sorted intervals into blocks
of 32, retaining partial tails. Alternate requests across two modeled
workers. Keep the latest completion per lane, its start on the reference
clock and a four-millisecond bucket for its duration. Allow each worker a
constant correction of −12 to 12 ms. Assume a barrier one millisecond
after the recorded last completion, zero residual travel and a wake delay
from zero to three milliseconds. The two timer options per worker report
time to wake in one- or two-millisecond buckets at costs 2 or 1. Only one
of 32 joins needs extra instrumentation. The speedup mostly reflects
narrow measurement intervals. Tests also enumerate all bucket durations
and probe subsets independently of the search.

**Skewproof.** Form blocks of 256 starts per capture, retaining partial
tails, alternate across two FIFO clients, subtract each block's first
timestamp and floor to 10 ms ticks. The modeled limiter accepts four
attempts every four ticks. Retries wait 1, 2, 4 and 8 ticks plus a constant
offset from 0 to 3 for each client. Both launch shifts are independently
0 or 1. The deadline is the last release plus block size plus 20 ticks.
All 448 evaluated schedules across seven blocks use the same FIFO and
tie rules in both simulators. The unshifted retry policy serves every
block under all four starts. Optimizing the offsets saves one worst-case
tick in one block. In five others it reduces attempts at the worst finish
time. These are counterfactual policies on recorded arrivals, not measured
throttling events.

## Two cases that challenge the original projections

The original clock study has just one ambiguous join, and the calendar
study is deliberately rich in overlapping dates. A [second run](sensitivity-arm64.json)
changes these conditions. Run `python3 sensitivity.py` on the same interpreter
to reproduce the experiment with 12 alternating pairs after one warmup.

* **Disjoint calendars.** Shift each successive group of four invitations by
  one additional weekday. No two series in a zone now share a wall date.
  Both methods still choose three normally and six with loss tolerance.
  The median falls from 14.439 to 12.165 ms. Reusing TZif objects and
  pruning repeated masks still helps here, but much less than before.
* **Adjacent completions.** Within each capture sort by completion and pair
  successive requests, leaving out one unmatched tail overall. Apply the
  original four-millisecond buckets and clock model to all 472 pairs.
  This deliberately stresses finishes close together. **198 pairs** now
  require a measurement. Of those, 31 cost three and 167 cost four.
  Across 5,508 feasible assignments, the full reports agree exactly.
  The median falls from 163.192 to 19.669 ms with propagation.
* **Cost-only check.** Project those same joins onto independent intervals
  of time remaining until wake. The [adjacent-crossing method](../../join_timing/adjacent.py)
  and [explicit enumeration](sensitivity.py) agree on the number of feasible
  assignments and minimum cost for each pair. The medians are 0.208 and
  1.127 ms respectively. This comparison starts with projected intervals
  and returns only two numbers. It cannot replace full decoder synthesis.

All measured calendar and flight controls are optimization ablations.
The small direct flight pricing oracle belongs to the test suite and
omits the chosen policy, the smallest forcing scenario set and replay.
