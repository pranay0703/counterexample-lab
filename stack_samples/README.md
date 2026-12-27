# What the Sampler Missed

A profiler sampled three stacks. A separate counter says each function ran once. Which function used the most exclusive time?

```sh
python3 stack_samples.py demo
python3 stack_samples.py profile.json
python3 -m unittest
```

In [this seven-tick trace](profile.json), render calls layout, which calls wrap. Two executions look identical at every sampled tick. The table shows the top frame. The program returns full stacks.

| Timeline | **0** | 1 | 2 | **3** | 4 | 5 | **6** | Hottest function |
|---|---|---|---|---|---|---|---|---|
| A | render | layout | layout | layout | wrap | layout | render | layout, 4 ticks |
| B | render | render | render | layout | wrap | layout | render | render, 4 ticks |

Four other timelines fit, including a tie. Every fixed schedule that resolves the full hot set must inspect all four missing ticks. **An adaptive schedule needs at most three.** Read tick 1 first. If it shows render alone, tick 2 settles the answer. Otherwise inspect tick 4 and possibly tick 5. The returned policy lists every possible reply and next step.

This assumes random access to a retained execution or exact replay. It cannot recover observations lost forever or promise the same behavior from another live run.

## Input and interpretation

Supply 2–24 equal-duration `ticks`, a positive integer sampling `period` no greater than the trace length, a `root`, and a `calls` map listing every function and its allowed direct callees. The first and last ticks have only the root frame. Each edge may keep the same stack, push one allowed frame or return one frame. Recursion is allowed. No inlining, simultaneous events, idle time or second thread is implied.

* `entries` counts every push, including the initial root. Use one integer count per function.
* `samples` contains complete root-to-top stacks at ticks 0, period, 2 × period and so on, strictly before the trace length.
* `available` lists up to ten additional zero-based ticks that can be inspected at unit cost. The query is the entire stack.
* `hot_sets` lists all possible sets of functions tying for most top-frame ticks. `witnesses` gives up to two examples, preferring distinct unique winners. `inconsistent` means no legal execution fits. `impossible` shows two timelines that still disagree on the answer after every available query.

## How the bound is checked

A depth-first traversal spends the remaining call counts and reserves enough edges for all required returns. To reach the next sampled stack, at best we can retain the common prefix, pop every remaining frame and push each missing one. Prune a branch if there are too few edges to do that or too few entries to supply those pushes and the mandatory pushes between later samples. Repeated frames count individually. For a fixed schedule, group the surviving paths by their observed stacks. A schedule works precisely when every group agrees on the full hot set. Search subsets by size.

For adaptive sampling, the cost is zero when the hot set is already determined. Otherwise choose a tick minimizing one plus the largest child cost. A constant observation never helps. Every useful split strictly shrinks the surviving set, so memoizing by that set is sufficient. Earliest ticks win ties.

The search can grow exponentially. Limit the input to 100 kB, eight functions, 150,000 traversal visits, at most 1,024 paths and 20,000 adaptive states. A limit error means the search was inconclusive.

[Call-stack sampling](https://www.cs.rice.edu/~johnmc/papers/csprof-ics05.pdf) and [an empirical study of Java profiler accuracy](https://doi.org/10.1145/3617651.3622985) motivate the measurement problem. This experiment asks which winner sets remain logically possible under exact sparse observations and how many retained frames suffice to distinguish them.

The planner stores each stack reply as a bit set over timeline IDs.
An intersection restricts any reply to the histories still possible.
The adaptive search skips a candidate once a single branch costs at
least as much as the current earliest minimizer. See the [CPython trace
comparison](../benchmarks/signals/) for an independent planner that groups
the original tuples directly.
