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
