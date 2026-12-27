# Retrying in Lockstep

Two clients each finish their work alone. Put them behind one fixed-window limiter and they repeatedly retry together until one gives up. What constant delay should each add to its retry schedule if either may start a tick late?

Run `python3 skewproof.py demo` or `python3 skewproof.py policy.json`.

```json
{"window":4,"capacity":1,"deadline":18,"retry":[1,1,1,1],"max_jobs":4,"skew":1,"max_delay":4}
```

The shortest failing workload has one job for A and two for B. B starts at 0, A at 1. Both are refused at ticks 1, 2 and 3. A takes the slot at 4 and B exhausts its retries at 5. Adding **2 ticks for A and 1 for B** completes all three jobs under all four startup combinations. Worst finish is tick 9.

## Replay the model

Each client drains a FIFO stream, sending the next job one tick after success. A window begins at every multiple of `window`, including zero, and restores `capacity` slots. A wins simultaneous ties. Each job gets one initial try plus the listed retry intervals. Add the client's constant delay to each interval. Exhaustion stops that stream. Attempts at the deadline still count. Rows show the tick and both actions. A dash means no attempt.

1. Search positive job-count pairs up to `max_jobs` per client in increasing total, then lexicographic order. Try all starts in the integer square from zero through `skew`. Require two joint refusals on successive synchronized attempts, unfinished work, and both isolated controls completing from the same starts. Report the first such witness. Synchrony is observed, not proven to be the only cause.
2. Freeze those job counts. For every pair of delays from zero through `max_delay`, maximize the lexicographic triple (unfinished jobs, completion tick, attempts) over all starts. Incomplete traces use deadline + 1 for completion. Pick the smallest worst triple with lexicographic tie-breaking. The audit includes the adversarial starts for every candidate. `robust` means zero unfinished jobs across the whole skew square.

The model allows 1–8 jobs per client, 0–5 ticks of skew, 0–8 ticks of added delay, 1–12 intervals of 1–500 ticks, a 1–500 deadline, 1–100 window length and 1–10 slots. No network calls, background traffic, clocks or jitter. See [AWS on retry synchronization](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) for operational context. This experiment computes deterministic offsets for a bounded workload and tie rule. It makes no production latency guarantee.

Run `python3 -m unittest` for a tick-by-tick cross-check of the event-driven search.

## What does one extra tick buy?

The `guarantees` table considers only delay pairs that complete all jobs for every allowed start. It separately maximizes completion time and total attempts across those starts. A fast run can generate more load than the slowest one, so each ceiling has its own replayable witness (`latest_starts` and `busiest_starts`).

| Added delays | Finish by | Attempts at most |
|---|---:|---:|
| 2, 1 | 9 | 8 |
| 2, 3 | 10 | 6 |

In the demo, allowing one extra tick reduces worst-case attempts by two. The solver keeps one lexicographically first delay pair per distinct guarantee, then drops every row for which another row improves either ceiling without worsening the other. An empty table means no candidate completes every skew. The original `best_worst_case` still ranks whole traces lexicographically. Its attempt count refers to that trace, and can fall below the all-starts ceiling.

## When jobs do not all exist at the start

Run `python3 arrivals.py case.json` for two known queues. The following
example releases the second job of stream A at tick 2.

```json
{"arrivals":[[0,2],[0,0,8]],"retry":[1,2,4],"window":4,"capacity":2,"deadline":25,"skew":1,"max_delay":3}
```

A stream's startup shift applies to each release in that stream. Even a
queued job must wait one tick after the previous success. A failure after
the last retry blocks the rest of that queue. Finish at the deadline counts.
The audit returns the worst (unserved count, finish tick, attempts) for
every offset pair, one adversarial start per pair and the minimax choice.
Unserved runs use deadline plus one as the finish tick. The [recorded
request comparison](../benchmarks/timing/) checks this two-cursor simulation
against a separate priority queue on every offset combination.
