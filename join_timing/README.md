# What Held Up Checkout?

Checkout waits for inventory and payment. Both services log sending their replies at tick 15. The front end resumes at tick 20. Which service held up checkout?

```sh
python3 join_timing.py demo
python3 join_timing.py checkout.json
python3 -m unittest
```

[The example](checkout.json) has 25 candidate clock alignments. Nine satisfy the message delays and scheduler evidence. Three put payment last, three put inventory last and three produce a tie. The counts describe feasible alignments, with no probability model attached.

An exact handoff timer costs five units. Two cheaper measurements together cost three, and they settle the question for every feasible alignment.

| Handoff time divided by 2, rounded down | Time from reservation to card reply divided by 11, rounded down | Last reply |
|---|---|---|
| 0 | 0 | Inventory |
| 1 | 0 | Tie |
| 1 | 1 | Payment |

The handoff takes 1, 2 or 3 ticks. The card reply leaves eight ticks after the handoff finishes. The first measurement isolates 1 and the second isolates 3. The solver constructs this decoder directly from event times. Remove either cheap measurement and `drop_tests` shows the resulting ambiguity. Remove the exact timer too to make that ambiguity unavoidable.

## Model another join

All units are integer ticks. Use one constant correction per clock, **added** to local event times. At least one clock must be the reference `[0,0]`.

* `clocks` maps host names to inclusive correction ranges. `events` maps each named event to its clock and timestamp.
* Each `transit` constraint lists two events and inclusive lower and upper bounds on their corrected time difference, later minus earlier. Include any required local processing and cross-host causality constraints.
* `join.replies` maps each send event to its known remaining transit duration. Arrival time equals corrected send time plus that duration. Every latest arrival belongs to the answer. The delay from the last arrival to the corrected `join.resume` event must fall in `join.wake_delay`.
* A candidate `probe` supplies an **independent** measurement of the actual elapsed time from one event to another, floor-divided by a positive width. Examples include externally referenced measurements or correlated hardware timestamps. Recomputing from the same unsynchronized logs would add no information. Costs are positive integers. Use the measured bucket IDs in `chosen` order to look up a row of `decode`.

The planner looks for a pair of feasible worlds with identical readings and different last-reply sets. Any working plan must add at least one instrument that separates that pair. Branch on all such choices, pruning repeated subsets and choices already worse than the best solution. Minimize total cost, then probe count, then input indices. If even all instruments fail, `impossible` gives a pair that no subset can separate. An inconsistent trace has no feasible assignment.

The input is capped at 100 kB, eight clocks, 8,192 candidate alignments, 64 events, 128 transit constraints and 12 probes. The technique applies to a single all-of join with specified transit times. It cannot infer arbitrary clock drift, network variability, service blame or critical paths across an entire system.

[CRISP](https://www.uber.com/in/en/blog/crisp-critical-path-analysis-for-microservice-architectures/) analyzes critical paths in microservices. [VAIF](https://raja.cs.tufts.edu/assets/pdf/toslali2021_paper.pdf) studies instrumentation selection. This experiment asks for the cheapest fixed measurements that identify a possibly tied final prerequisite under every feasible clock alignment.

## Replay an alignment

Pass the trace and the `corrections` dictionary from a reported example to `reconstruct(spec, corrections)`. A vector with a missing, extra, noninteger or out-of-domain coordinate raises `ValueError`, even if the computed durations look plausible. An in-domain vector inconsistent with the travel or wake evidence returns `None`. Otherwise the returned arrivals, wake delay and last replies can be compared directly with the example. As a cross-check, the tests shift each host's local epoch while translating its correction range in the opposite direction. This leaves all feasible arrivals and the decoder unchanged.

## Prune clock domains before enumerating

A transit interval implies lower and upper bounds on the difference of two
clock corrections. Forward and reverse propagation tighten both domains.
All replies precede resume by at least the minimum wake delay, but only a
last arrival must be within the maximum delay. Applying the latter to all
replies would discard valid explanations. The final per-vector replay
remains authoritative. [Compare the exhaustive and pruned runs](../benchmarks/timing/)
on 945 recorded browser requests grouped into modeled joins.

## A closed form when each clock belongs to one reply

For exactly two replies, independent integer arrival-to-wake intervals
and the timer prices used in the [sensitivity study](../benchmarks/timing/),
`adjacent.timer_cost(a, b, latest)` returns the feasible population and
minimum price. It does not emit a decoder. Times count backward from
wake, so the smaller one must be at most `latest`. Count the feasible
rectangle by removing the single corner where both exceed that bound.

Within any two timer buckets, the surviving integer grid stays connected.
From each point one can decrease either coordinate toward the lower-left
corner without leaving the grid. Thus a change in the last-reply answer
always has an adjacent pair witnessing it. Along one axis it can occur
only immediately before or after a feasible tie. All those necessary
crossings form an interval of integer steps. An empty interval needs no
timer. A single odd-to-even step is visible to a width-two timer. Any
other nonempty interval requires a width-one timer. Add the two prices
because a change on one axis cannot be distinguished by the other timer.
Use the full solver for coupled clocks, other probe widths or witnesses.
