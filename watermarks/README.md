# After the Watermark

Two ordered producers deliver the same records. On one interleaving, the windows close with totals **7 and 3**. On another, every record is late. Which totals can actually occur together, and which ordering promises would protect every record?

```sh
python3 watermarks.py demo
python3 watermarks.py delayed.json --order pause advance back high low refund first last
python3 -m unittest
```

In [delayed.json](delayed.json), the returns producer goes idle. While it is idle, orders can advance the global watermark to 20. Resuming returns cannot rewind it. The second command shows the resulting loss at every delivery step.

| Totals in windows [0, 10) and [10, 20) | Legal delivery orders |
|---|---:|
| 0, 0 | 30 |
| 0, 3 | 5 |
| 2, 3 | 1 |
| 5, 0 | 4 |
| 5, 3 | 12 |
| 7, 3 | 4 |

The marginal ranges allow 7 and 0, but that combination never appears. The high event arrives before the low event on the same producer. Once the second window has closed, the first must already be closed too.

The cheapest lossless plan costs **4**. Require `back` before `advance` and `low` before `first`. Four legal orders remain. Remove either fence to see a concrete failing order under `plan.drop_tests`. Of all 128 subsets, 92 create cycles. A cycle would “prevent” every loss by preventing every execution, so these subsets are inadmissible.

For larger streams, the [Go engine](engine/) counts merged prefixes and emits concrete witness orders. It accepts the same JSON with up to 64 actions. The Python implementation below remains an exhaustive reference.

## Input and replay

* Specify 1–8 positive, strictly increasing integer `ends`. The first half-open window begins at zero. The next starts at the previous end.
* Each of 1–4 `producers` supplies a nonempty list of actions. Use at most ten total actions. Begin every action with a unique string ID. Actions are `[id, "data", time, value]`, `[id, "mark", time]`, `[id, "idle"]` and `[id, "resume"]`. Integer magnitudes are bounded by one billion. Data timestamps must fall within the windows. Values may be negative.
* Producers begin active with local watermark zero. Local marks cannot go backwards, even across idleness. An idle producer must resume before sending more events. The global watermark is the greatest minimum active watermark seen so far. When nobody is active it stays put. A record is lost if its window ends at or before the current watermark. End of input closes remaining windows.
* The optional `before` list of ordered ID pairs imposes cross-producer dependencies. A replay order must respect those and the producer chains. Optional `fences` gives up to twelve extra `[earlier, later, positive_cost]` triples. The replay command enforces the base graph only, so a counterexample after removing a fence can be inspected. File limit is 128 KiB.
* The report lists every attainable joint output with a witness, and both extremal schedules for each coordinate. Lossless means **no dropped record**, even when dropped amounts would cancel.

## Exact optimization

Enumerate linear extensions of the base graph. Tag each order by the bit mask of candidate fences it satisfies. A candidate plan accepts an order exactly when its mask is a subset of that order's mask. A superset sum transform accumulates counts, examples and failure witnesses for all plans in O(f × 2ᶠ) work after tagging, where f counts fences. Exclude cyclic and lossy plans, then minimize cost, fence count and ascending indices in that order.

If no plan succeeds, `maximal_conflicts` shows a lossy schedule for every maximal attainable fence mask. Every viable plan is contained in one of these masks and therefore admits the corresponding loss. Tests independently rebuild the graph for all 128 example plans.

[Flink's event-time model](https://nightlies.apache.org/flink/flink-docs-master/docs/concepts/time/) and [work on stream watermarks](https://cs.uwaterloo.ca/~kdaudjee/DaudjeeKlinkSIGMOD21.pdf) motivate this bounded experiment. It uses explicit pauses, zero allowed lateness and final sums. It does not emulate processing-time timers, retractions or the internals of any engine.
