# What the Snapshot Forgot

**What is the smallest piece of old event history you must keep for a future read model?** Suffixstate compiles a finite projection upgrade into an executable transition table. It also prints a pair of histories that explains why a migration based on the old snapshot alone could fail.

## Run

Use Python 3.11 or newer. No dependencies.

```sh
python3 suffixstate.py demo
python3 suffixstate.py orders.json
python3 suffixstate.py - < orders.json
python3 -m unittest discover
```

In [orders.json](orders.json), an empty history and `["flag"]` both leave an order open. Even the new read model says `open` for both. Append `ship`, and one returns `done` while the other returns `review`. A migration test that only compares today's responses would miss the lost flag.

The compiler finds **one extra bit** is necessary and sufficient. These are the four rows it emits, abbreviated here.

| Old snapshot, tag | Read now | After flag | After ship |
|---|---|---|---|
| open, 0 | open | open, 1 | closed, 0 |
| open, 1 | open | open, 1 | closed, 1 |
| closed, 0 | done | closed, 0 | closed, 0 |
| closed, 1 | review | closed, 1 | closed, 1 |

To run the table, index rows by `at`, start at `initial`, and replace the current pair with the row's `steps[event]` after each append. The row's `read` is the observable output. To recover a shortest example history for any row, follow its `via.from` references back to the initial row, where `via` is null. Collect each `via.event` and reverse the list. Each pointer targets an earlier row. This keeps the table compact even when a long path leads to thousands of distinct state pairs. Only the final collision report expands its two histories and suffix.

**Backfill matters.** Store the tag from the beginning or rebuild it by replaying history. A non-null collision proves that some old snapshots cannot be upgraded from their state alone. A lost history cannot be decoded retroactively.

## Why minimal

Both machines consume the same events. First, split new states by their read values. Repeatedly split again when any event produces different successor classes. At convergence two states share a class exactly when every possible continuation gives identical reads. A split at depth *d* implies an observable difference within *d* events.

Then traverse the reachable product of old and new states. If one old snapshot can accompany *k* different future behaviors, any deterministic implementation needs at least *k* tags for that snapshot. The table assigns exactly one tag to each of those behaviors and reuses tag numbers across old snapshots. Taking the maximum *k* gives the minimum **fixed** tag alphabet. Suffixstate minimizes the sum of the two colliding history lengths, then finds a shortest distinguishing continuation for the selected pair.

## Scope

Each of `old` and `new` needs an `initial` state and a total `steps` map from states to event-to-state maps. `new.read` maps every new state to an observable string. Use nonempty labels of up to 128 characters, at most 64 states per model and 16 distinct events. The old state must be fully exposed by the snapshot. Encode ignored events explicitly as self-loops. All event words are considered legal. Unbounded payloads, wall-clock reads, partial transitions and external effects are outside the model.

[Event sourcing](https://learn.microsoft.com/en-gb/azure/architecture/patterns/event-sourcing) motivates the replay problem. The compiler applies classical finite-state partition refinement and breadth-first search to a specific question about retaining a fixed old state, with a minimum tag budget and replayable counterexample. The underlying algorithms are established.

## Verify a saved upgrade

```sh
python3 suffixstate.py demo > upgrade.json
python3 suffixstate.py demo --verify upgrade.json
```

The checker traverses the submitted table together with the requested new
projection. Every reachable pair must agree on its read and preserve the
legacy snapshot on every event. If reads diverge, the checker reports a
shortest failing history. Checking a finite graph covers arbitrarily long
event words, including cycles.

A second pass starts at pairs of states with unequal reads and walks
**backward** to find shortest separating suffix lengths. Two tags at the
same snapshot must have a finite separating distance. This supplies a
lower bound on the number of tags without invoking the compiler's
partition refinement. The checker also verifies shortest back pointers,
collision histories and the submitted suffix. The largest permitted
models can have up to 262,144 table/state pairs.

The [CPython decoder benchmark](../benchmarks/storage/) learns a 16-state
machine by feeding text chunks to the standard library. A snapshot of its
pending carriage return requires eight extra tags to recover all newline
types seen so far. A smaller question can require less history. Reporting
only whether styles are mixed takes five tags.
