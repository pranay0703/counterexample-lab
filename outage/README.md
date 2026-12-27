# Did the Meter Go Dark?

Four overlapping shift reports give only rounded averages. A site is considered offline whenever the meter reads 1 or less. **Could an eight-tick outage hide in those averages?**

```sh
python3 outage.py demo
python3 outage.py shifts.json
python3 -m unittest
```

[The fixture](shifts.json) admits 5,564 distinct integer signals. Every signal contains at least two consecutive offline ticks. Just one reaches eight. That run starts at tick 2 in the trace below.

```text
tick     0  1  2  3  4  5  6  7  8  9 10 11
value    3  2  1  1  1  1  1  1  1  1  2  3
```

The histogram counts signals by longest outage. For each extreme, `possible_starts` includes every location attaining that duration across histories with that extreme, including tied runs. Zero duration has no start. The counts carry no probability assumptions.

## When reports disagree

Save this contradiction as JSON and pass its path to the same command.

```json
{"ticks":2,"ceiling":2,"max_change":1,"offline_at_most":0,
 "means":[[0,1,0],[1,2,0],[0,2,1]]}
```

Each one-tick report requires zero, yet the pair must average at least half. Any two reports can be true. The solver tests subsets by cardinality, then index order, and returns the first impossible set. For each omitted report it supplies a signal satisfying the other reports **in that set**.

## Model and limits

Use integers. The signal runs from 0 to `ceiling` (1–15), changes by at most `max_change` between adjacent ticks, and counts as offline at or below `offline_at_most`. Both parameters lie within the signal range. Supply 1–64 ticks and up to ten means. Each triple gives an inclusive start, exclusive stop and reported integer mean. A half rounds upward. A report of m for n ticks permits exactly those sums S with (2m−1)n ≤ 2S < (2m+1)n.

A dynamic program combines prefixes with equal last value, unfinished window sums, trailing outage and longest outage. These quantities determine how every future suffix affects feasibility and duration. Each state retains a path count, one example and the union of start positions. A new record clears the old positions. For each open window, extend the last reading by decreasing as fast as possible down to zero or increasing as fast as possible up to the ceiling. The two ramps give the smallest and largest remaining sums under the change limit. If neither the sums nor anything between them can reach the rounding interval, the state can be discarded. Passing this test alone does not prove simultaneous feasibility across overlapping windows. Sums expire as soon as a window closes. Feasibility-only runs drop the outage dimensions. There are limits of 50,000 states per layer and two million candidate transitions across the entire search. An exhausted budget raises an error.

[Prior work on overlapping time series](https://www.mdpi.com/1424-8220/25/3/895) estimates disaggregated signals. This experiment asks which outage durations are provably possible under a discrete model. For continuous measurements at known instants, see [Time Above the Line](../exposure/).

Before enumerating histories the solver also asks, at every tick inside
each window, what total is possible if the signal has value v there.
The two steepest legal ramps on either side give the extremes. Reject
values whose entire interval misses the rounding band. Propagate all
remaining lower and upper bounds forward and backward at the slope
limit. This lets a future report prune the first layer, even before any
of its samples has been visited. See the [NOAA threshold-run replay](../benchmarks/signals/).
