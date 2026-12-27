# Counting delivery orders without listing them

[After the Watermark](../README.md) checks how reordering data, marks and idle notifications changes window totals. Its Python reference visits every order. This Go implementation merges histories with the same possible futures, counts their multiplicity with `math/big` and keeps one replayable order per state.

## Reproduce

From this directory, with Go 1.22+ and Python 3.11+ for the differential checks, run these commands. There are no module downloads.

```sh
go test ./...
go vet ./...
go build -o ./window-count .
./window-count ../delayed.json
./window-count medium.json
./window-count stress.json
python3 crosscheck.py ./window-count
```

The executable accepts [the reference JSON format](../README.md#input-and-replay) and emits JSON to stdout. It computes exact integer counts, joint output vectors, witness orders, per-window extrema and the least-cost lossless set of fences. Up to 64 events can be supplied across four chains. When processing very large counts in another language, use a JSON reader that preserves arbitrarily large integers.

| Fixture | Orders | Lossless | Joint outputs | Distinct states | Peak layer |
|---|---:|---:|---:|---:|---:|
| [Idle producer](../delayed.json) | 56 | 4 | 6 | 101 | 27 |
| [Four producers](medium.json) | 25,200 | 12,840 | 11 | 999 | 231 |
| [Delayed corrections](stress.json) | 235,809,301,462,142,612,780,721,600 | 58,952,325,365,535,653,195,180,400 | 8 | 352,478 | 20,163 |

The stress fixture has four independent twelve-event producers. Each emits data for six windows. The first producer marks its initial window after its initial record. The other three each send a correction after marking that window. All three corrections survive exactly when the orders producer takes its second step last among the four second steps. By symmetry, one quarter of all 48! / (12!)⁴ shuffles are lossless. The Go test checks both numbers independently. All three proposed fences are required to protect those corrections. The plan retains exactly the lossless quarter.

## What a state remembers

* The four producer cursors fix which events have arrived, each active flag, each local mark, and which dependencies remain. Compile these facts once per local prefix.
* The global mark can stay high after a producer resumes. Retain the **number of closed windows**. Two marks that close the same windows remain equivalent under future minimum and maximum operations. While all sources are idle the frontier stays fixed.
* Keep the current sums and a separate loss bit. A dropped zero, or two losses cancelling in the sum, still invalidate a policy.
* Record which candidate fences were satisfied when their second endpoints arrived. The cursors distinguish undecided fences from already violated ones.

From any two prefixes with this same key, the next legal producer choices and their effects coincide. Adding counts on identical successors therefore preserves the count of every complete order. Witnesses need only two bits per producer choice. Replaying the retained path reconstructs the specific lost IDs, even when another path in the state lost different records. The program visits producers by sorted name for repeatable witnesses. The Python enumerator visits events by name, so witnesses can differ.

A superset transform over final fence masks counts every plan, including cyclic plans with no execution. For a feasible optimum, removing any chosen fence yields a concrete lossy order. If no valid plan exists, each maximal viable fence set has a lossy witness that also refutes all its subsets.

## Limits and checks

`stats.states` counts all distinct prefixes **after merging**, including the initial state. `stats.transitions` counts legal one-event expansions of merged states and `stats.peak_layer` is the largest frontier. Two adjacent frontiers and the new layer's index can be resident together. These counts do not measure elapsed time. Large outcome spaces can still be exponential. A run exceeding 60,000 states in one layer, 3,000,000 transitions or 4,096 joint outputs fails without a partial count.

The differential check uses two fixtures and 128 seeded small cases. It compares counts, all joint frequencies, extrema, policy costs and the feasibility audit. It replays each returned witness through the Python reference, including counterexamples after removing constraints. The stress fixture exceeds the reference's ten-event budget and is checked separately by the combinatorial identities above.

## Which individual record is at risk?

```sh
./window-count --losses stress.json
```

This second query counts, for each data ID, all legal deliveries in which it is dropped. It observes base dependencies and leaves **every optional fence unselected**. In the stress case, each correction is dropped in exactly 93,117,809,865,970,311,557,007,600 orders. These marginals overlap. They cannot be added to obtain a count of lossy schedules. No probability distribution on orders is assumed.

The query discards output sums, earlier losses and fence masks from the state. First memoize how many suffixes complete each reachable pair of producer cursors and closed-window count. Then sweep forward by depth, counting prefixes. For an edge dropping a particular record, multiply its incoming prefix count by the destination's suffix count. Every complete delivery containing that loss crosses exactly one such edge. The two passes share 28,561 states on this fixture. The reported transition count counts each reachable transition once. At 250,000 states the query refuses further growth.

## Counting around one delivery

```sh
./window-count --marginals stress.json
./window-count --marginals stress.json ../delayed.json
python3 ../catalog/order_statistics.py --engine ./window-count
```

For independent, continuously active producers, each window has a first
closing position on each chain. A tagged record arrives too late exactly
when **all** chains have reached their positions before delivery. Check the
record's own chain first. If it has not closed the window, or another chain
never closes it, the answer is zero. Different chain lengths and multiple
marks per chain are allowed.

Split the tagged chain about the record. Suppose a partial interleaving has
`j` events before it and `r` after it. Add any other chain of length `n`.
For each permitted prefix length `k` from that chain's closing position
through `n`, there are `choose(j+k,k) × choose(r+n-k,n-k)` ways to insert
its prefix and suffix. Accumulate their weighted counts at prefix length
`j+k`. Removing the newly inserted chain uniquely recovers the previous
interleaving and split. This counts each order once. The final sum uses
arbitrary precision, as does the multinomial count of all deliveries.

The split method reports `"method": "split"`. Here `states` counts reachable
prefix lengths per record and stage and `transitions` counts extensions of
those lengths. These counters have different units from the cursor search.
An idle notification or dependency automatically selects the original
`--losses` search, which omits the method field.

Both flags accept 1–256 files. One input produces a single object and
multiple inputs produce an array in input order. A bad input fails the
whole batch before any results are printed. See the [paired timings and
independent integral check](../catalog/README.md#unequal-chains-and-multiple-marks).
