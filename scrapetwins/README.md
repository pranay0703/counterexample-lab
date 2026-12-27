# The Histogram After a Restart

**Can the same histogram prove both a passing and a failing service-level objective?** Give Scrapetwins a finite traffic model and a menu of extra observations. It produces two indistinguishable request histories with opposite verdicts, then finds the cheapest ways to rule out *every* such pair in the model.

## Try it

Python 3.11+, standard library only.

```sh
python3 scrapetwins.py demo
python3 scrapetwins.py reset.json
python3 scrapetwins.py - < reset.json
python3 -m unittest discover
```

In [reset.json](reset.json) the target is zero requests taking more than two time units. A restart before tick 3 erases the evidence of a slow request at tick 2. A scrape at tick 4 sees zero requests, exactly as it would on an idle service.

Adding a scrape just before the restart still leaves a second ambiguity. After the restart, latencies **2 and 2** pass, while **1 and 3** fail. Both give count 2, sum 4 and two requests at or below 5. The missing information is real even when the sum is exported.

Across all 625 possible histories the tool finds two efficient plans.

| Scrape ticks | Finite bucket bounds | Resident counters | Values read |
|---|---|---:|---:|
| 1, 2, 3, 4 | 5 | 3 | 12 |
| 2, 4 | 2, 5 | 4 | 8 |

Use the first plan to minimize counter storage or the second to minimize transfer. Each plan has `drop_tests` showing what breaks if you remove any one addition. To see an impossible case, set `extra_scrapes` to `[2]` and `extra_buckets` to `[]`. The witness under `impossible_even_with_all` defeats the entire menu.

## Contract

- In each of `ticks` discrete steps, zero (idle) or one request completes. `latencies` lists allowed positive integer durations. All histories over this alphabet are possible.
- A known `reset_before` tick clears all counters before its request. Each `scrapes` tick reads the counters after its request. Ticks are one-based. Rows contain count, sum, then cumulative counts for sorted inclusive `buckets`. Count doubles as the +Inf bucket.
- The objective fails when more than `max_slow` requests exceed `slow_above` across the whole horizon, including pre-reset traffic.
- All base instruments stay in place. Choose any subset of `extra_scrapes` and `extra_buckets`. Counters cost one unit each and every scrape reads them all. The frontier contains one plan per nondominated pair of total counter count and total values read.

The reference solver groups histories by the entire scrape transcript. A group containing both verdicts disproves identifiability. Witnesses minimize the total number of requests across both histories, breaking ties lexicographically. Plans already dominated by a successful budget can be skipped. A collision with every optional instrument enabled proves that no subset works.

This is an exact analysis of a **bounded model**. A null witness means the verdict is determined in this model, including when all histories have the same verdict. It says nothing about unknown resets, concurrent completions, jitter, sampling errors or arbitrary production traffic. Both engines allow at most ten optional instruments. The exhaustive reference allows up to 12 ticks, 30,000 histories and one million history/plan combinations before deletion checks.

[Prometheus histogram guidance](https://prometheus.io/docs/practices/histograms/) describes cumulative buckets and threshold selection. [Histogram Bucket Designer](https://protooli.com/histogram-buckets/) helps choose boundaries. Scrapetwins jointly varies scrape times and bucket bounds under resets and supplies concrete counterexamples. It does not run PromQL or simulate its rate extrapolation.

## Scaling beyond enumeration

```sh
python3 scrapetwins.py medium.json --engine exhaustive
python3 scrapetwins.py medium.json --engine blocks
python3 scrapetwins.py stress.json --stats
```

The first two commands return the same full report, including tie-breaking and every deletion witness. The third models 48 ticks and five possibilities per tick, or **5⁴⁸ histories**. It constructs 490 histograms across five cached interval tables. The result requires all three pre-reset readings and the extra bucket at 2. A histogram here represents a multiset of readings within one interval, not a complete history.

### Why the compression is exact

1. Split the timeline at scrapes and resets. Within each reset period, two sequences have identical cumulative readings exactly when their observed interval increments agree. Any tail erased by a reset or left after the final scrape is invisible.
2. Within one observed interval only the multiset matters. Enumerate each multiset once in sorted order, with idle ticks first. For every increment and slow count, keep the earliest representative in lexicographic order. Pair representatives producing the same increment. In an invisible tail, idleness is optimal on the passing side and only slow requests can help the failing side.
3. Combine intervals by dynamic programming on the two running slow counts. Discard a passing prefix above the allowance and saturate the failing count at the first violation. Equal states have identical continuations. Keep the minimum total request count, breaking ties by the two prefixes. Replay each returned pair with the original counter implementation.

The default `blocks` engine allows up to 64 ticks. Its limits are 40,000 histograms per interval table, 250,000 across the run, and two million local pairings plus attempted joins. Work includes the budget search and deletion checks. A long unobserved gap is cheap. A long observed interval with many allowed latencies may exhaust the budget. That produces an error, never a false guarantee.

### A lower bound before the search

If failure is possible, every reset period must be sampled on its last tick, including the final period. Otherwise place exactly `max_slow` slow requests anywhere among the other ticks. Switching the hidden tick from idle to slow changes the verdict without changing any sampled row. This proves the missing scrape is required even if every bucket is available. The optimized search enumerates only supersets of those mandatory readings. An always-passing model needs no extra instruments. The exhaustive reference keeps all schedules for comparison.
