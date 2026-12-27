# Recovering a Two-Slot Save

A game alternates between two save slots. The loader sees two occupied slots and a pointer. After a power loss, the pointer says **right**. Could reading right still lose an acknowledged save?

```sh
python3 save_recovery.py demo --check 2 3
python3 save_recovery.py demo
python3 save_recovery.py rotating.json --check 2 3 4
python3 -m unittest
```

The first command checks two selected flushes from [rotating.json](rotating.json). Two possible crashes expose exactly the same labels to the loader.

| Crash | Left generation | Right generation | Pointer | Only legal choice |
|---|---:|---:|---|---|
| First save acknowledged | 0 | 1 | right | right |
| Second save acknowledged, pointer still stale | 2 | 1 | right | left |

The middle columns are known only to the simulator. No deterministic reader of the visible labels can handle both crashes. This is stronger evidence than finding one incorrect implementation.

The second command searches both the writer's flush schedule and the reader's decision table. For total cost **5**, barriers **2, 3 and 4** suffice. The reader follows the pointer on all 13 surviving modeled cuts. Each dropped barrier has a counterexample. Try `--check 2 5` to see why flushing both slots together at the very end can still expose the wrong value during a save.

## Model a protocol

* Start with 1–5 named slots in `initial`, each containing generation zero. A slot has a visible string label. Only slots listed in `readable` can return payloads. A metadata pointer may have a visible label without being readable.
* Each of 1–5 sequential `saves` lists writes as `[slot, label]`. One write atomically replaces that slot's hidden generation and visible label when it reaches durable storage. Use at most one write to a slot per save and 12 writes total. A changed payload can have the same visible label.
* Writes may become durable independently across slots and in issue order within a slot. A barrier forces the latest issued write in every listed slot to storage. Each candidate has a one-based global write position `after`, a nonempty `flush` list and a positive integer `cost`. Supply up to 12 candidates. Indices in the report and `--check` are **zero-based**. Use an empty `--check` for no barriers.
* A save is acknowledged immediately after its last write and selected flushes. Recovery must return the last acknowledged generation or the pending generation, if any. The decoder sees only the tuple of durable labels, picks one readable slot, and cannot inspect payloads first.

## Why the search works

At each cut, a slot can hold any version from its last forced version through its latest issued version. Enumerate that Cartesian product before flushes and after acknowledgments. A crash partway through a flush gives one of the already included pre-flush states. For each crash, record which candidate flushes exclude it.

All cuts with identical visible labels need a common legal choice. Intersect their legal slot sets. An empty intersection yields a conflicting family, reduced until deleting any member would resolve that family. Any feasible extension must block at least one of those cuts. Branch only on such barriers, exploring plans by cost, then count, then index order. The first feasible decoder is optimal. If even selecting every barrier leaves a conflict, the candidate menu is insufficient.

The tests independently enumerate all 64 barrier subsets and four pointer-based readers on the demo, using explicit propagation races. This is a finite abstract persistence model. Actual filesystem rename, directory, torn-write, device and durability semantics are outside it. No real save files are touched.

[Ferrite](https://unsat.cs.washington.edu/papers/bornholt-ferrite.pdf) and [DepSynth](https://assets.amazon.science/1a/21/f74ead4846eca9f0d37d9d1f3a66/synthesis-aided-crash-consistency-for-storage-systems.pdf) study persistence and synchronization synthesis. This experiment also asks which deterministic recovery rule is possible with restricted observations, and shows the collision when information is missing.

## Which barriers have no substitute?

`python3 save_recovery.py demo --all-plans` finds **15 safe selections out
of 64**. Only barrier 3 occurs in every safe plan. Four inclusion-minimal
choices cost 5, 7, 10 and 12. If barrier 2 is unavailable, the cheapest
remaining choice is 0, 1, 3, 4. Run `--check 0 1 3 4` to get its decoder.

Each bit in a Python integer represents a plan. For each visible observation
and possible read, OR together the plans that admit a crash where that read
is wrong. Intersect the masks across reads to get plans with no valid choice
for that observation. A plan must survive every observation. Adding a flush
only removes possible crashes, so all safe plans can be reconstructed as
supersets of the returned alternatives. This check shares the crash model
with the best-first solver but uses a separate search algorithm.

Plan masks are constructed by dividing an all-ones bit vector into
alternating blocks. Shifting the safe plans without a given barrier by
its numeric weight identifies all the plans made redundant by that barrier.
Only minimal survivors need conversion back to lists. The
[LMDB experiment](../benchmarks/storage/) checks this against an explicit
NumPy matrix on an observed rotation of root metadata pages. Crash ordering,
visibility and flush choices remain model inputs.
