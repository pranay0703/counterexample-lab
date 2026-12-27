# What survived a page-load histogram?

These [Google Lighthouse test artifacts](https://github.com/GoogleChrome/lighthouse/tree/f4d6ae061d5d8110794ab450d1e9957be8b9edea/core/test/fixtures/artifacts) contain recorded Chrome network events. We keep only derived duration aggregates from four captures. The question is whether a monitoring system could reconstruct the number of requests slower than 150 ms using just coarse histogram counters.

Run from `scrapetwins/` using Python 3.11 or newer.

```sh
python3 observed.py lighthouse/cnn.json
python3 -m unittest test_observed test_transcripts
python3 lighthouse/derive.py    # optional online provenance check, requires curl
```

| Capture | Matched HTTP(S) requests | Scrapes | Fewest slow | Most slow | Recorded slow |
|---|---:|---:|---:|---:|---:|
| [AMP](amp.json) | 41 | 3 | 2 | 25 | 19 |
| [CNN](cnn.json) | 828 | 52 | 142 | 342 | 254 |
| [Intercom widget](intercom-widget.json) | 38 | 3 | 10 | 33 | 15 |
| [Video embed](video-embed.json) | 38 | 3 | 8 | 16 | 10 |
| Independent captures combined | 945 | 61 | 162 | 416 | 298 |

Across all four captures, **162 to 416 requests** could exceed the threshold while reproducing every exported counter and duration sum. Without the sums the range would be 158 to 418. The captured count of 298 is held out from both optimizers. A new bucket at 150 ms would determine the answer exactly by subtraction.

### Provenance and scope

[The derivation](derive.py) fixes a Git revision and SHA-256 digests for the four compressed `devtoolslog.json.gz` files (about 2 MB combined). It uses [Chrome DevTools Protocol network events](https://chromedevtools.github.io/devtools-protocol/tot/Network/), matching a loading completion to the most recent request start for that ID. A redirect replaces the start. Failed, unmatched, non-HTTP(S) and negative-duration records are excluded. The duration is the difference of monotonic timestamps, rounded to the nearest millisecond with ties up. Completion time orders the readings. No URLs, request IDs, headers or payloads are stored here.

The recordings are real browser workloads from a test corpus. The histogram configuration is simulated. Group consecutive completions into blocks of 16, retain the last partial block, and emit cumulative counters at 50, 100, 250, 500 and 1,000 ms. Assume integer durations from 0 through 3,000 ms, a cap checked against every included duration. The threshold and cap are experiment parameters. The measured duration can include browser and network effects. These samples do not estimate present-day site performance or production service quality.

Data attribution — aggregate measurements derived from [GoogleChrome/lighthouse](https://github.com/GoogleChrome/lighthouse/blob/f4d6ae061d5d8110794ab450d1e9957be8b9edea/LICENSE), [Apache License 2.0](../../tzprobe/fixtures/LICENSE_APACHE). The original network logs remain upstream. The optional derivation compares freshly computed data against the local JSON and writes nothing unless passed `--write`.

## How much does specialization buy here?

The [comparison](compare.py) times one batch of **all four captures**. Both implementations start from the same in-memory counters, with the recorded slow counts removed. Both parse the snapshots, find both extrema, construct duration histograms for each window and replay both witnesses against the counters. The two optimizers share the parser and replay code. Replay checks the feasibility of each witness. Equality of the independently optimized bounds checks optimality across methods. Every trial checks both counts against the warmup result. The comparison also checks that each held-out count lies within its corresponding bounds.

| Inversion method | Median per batch | Range over 20 trials |
|---|---:|---:|
| [Direct integer inequalities](../observed.py) | 0.440 ms | 0.417–0.700 ms |
| [SciPy MILP](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html) with [HiGHS](https://highs.dev/) | 3.604 ms | 3.426–4.566 ms |

The integer program splits the one bucket crossing the threshold, assigning a nonnegative integer count to each resulting cell. Counts must reproduce each bucket exactly. The total duration must lie between the sums at cell minima and at cell maxima. The objective counts requests in cells strictly above the threshold. A sparse block matrix combines all windows in a capture for two solver calls, one per direction. The adapter requests a zero relative MIP gap, requires successful termination and checks integrality before constructing its own witnesses from the upper endpoints.

[Raw samples and environment](macos-arm64.json) come from one ARM64 Mac with CPython 3.14.5, NumPy 2.5.2, SciPy 1.18.1 and HiGHS 1.12.0. The script uses one thread, one discarded warmup per method and 20 paired trials with alternating order. File loading and imports are excluded. The **8.19× ratio of medians** includes model setup and Python interface costs. It applies only to these small observed-counter inversions. The data say little about larger models, solver internals or the separate scrape scheduling problem.

The optional benchmark requires the NumPy and SciPy versions above, including SciPy's bundled HiGHS version API. From `scrapetwins/` run the comparison offline.

```sh
nice -n 10 python3 lighthouse/compare.py --pairs 20
```

## Recovering percentiles

Four browser captures, four nearest-rank percentiles each. The
[trial archive](percentiles-arm64.json) keeps all endpoints, recorded
percentiles and samples. The raw durations were held out from the solvers.

| Capture | Minimum p99 | Recorded p99 | Maximum p99 |
|---|---:|---:|---:|
| AMP | 1,001 ms | 1,261 ms | 2,643 ms |
| CNN | 501 ms | 800 ms | 1,000 ms |
| Intercom widget | 1,475 ms | 1,834 ms | 2,371 ms |
| Video embed | 639 ms | 801 ms | 1,000 ms |

Across all sixteen p50, p90, p95 and p99 queries, the [bucket capacity
search](../quantiles.py) took 0.130 ms per batch. A NumPy grid computing
every distance in each relevant bucket took 0.250 ms. Repeated threshold
inversion using the earlier slow-count bounds and memoized cutoffs took
1.394 ms. All three parse each transcript once and check sums. The grid
shares the capacity argument. The threshold control uses the original
count inequalities. Small exhaustive tests use neither argument.

Run `python3 percentiles.py --check` here with NumPy for offline replay.
Omit `--check` to repeat 24 rounds in all six orders after one warmup,
excluding imports, file loading and comparisons. To regenerate the held-out
readings, supply `--source DIR` with the four pinned gzip inputs described
above, named `amp.gz`, `cnn.gz`, `intercom-widget.gz` and `video-embed.gz`.
The [driver](percentiles.py) checks both source digests and aggregates.
