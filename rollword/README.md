# Two Credits, One Balance

**Find the shortest sequence of successful writes that loses an acknowledgment only during a rollout.** Each candidate runs on fresh SQLite databases under three routing policies. The old and new clients must each preserve the invariant at every prefix when used alone.

```sh
python3 rollword.py demo
python3 rollword.py search demo.json --depth 4 --budget 5000 > witness.json
python3 rollword.py replay demo.json witness.json
python3 -m unittest
```

Python 3.11+ with SQLite. The demo models a migration from a legacy balance to a shadow balance. Both clients record receipts. Each increments only its own balance. The read path takes the larger balance. After two credits the traces end here.

| Routing | Legacy | Shadow | Receipts | Check |
|---|---:|---:|---:|---|
| old, old | 2 | 0 | 2 | pass |
| new, new | 0 | 2 | 2 | pass |
| old, new | 1 | 1 | 2 | fail |

The first mixed failure appears after three database runs. Change the new update to `UPDATE wallet SET legacy=legacy+1, shadow=legacy+1` and search again. All 28 runs through length four clear the check. The test suite exercises both cases.

## Write a scenario

Copy [demo.json](demo.json). Supply deterministic, trusted SQL.

- `schema` initializes the shared rollout schema and initial data. Foreign keys start enabled.
- `operations` names 1–16 requests, each with `old` and `new` arrays of single statements. Model each request as one transaction. Leave transaction control to the runner. Encode concrete argument choices as separate requests.
- `observe` is a read-only SQL query after each commit. It must return one row whose first column is an integer `ok` of 0 or 1. Add unique JSON-compatible columns to explain the verdict. The optional parameter `:step` counts committed requests from 1.

## What the search establishes

A word is a sequence of request names. The search iterates lengths from two upwards, then lexical words and old-first routing choices. Two is the shortest possible mixed route. If either control ever fails, the entire word is ineligible. For eligible words, all mixed routes are tried until a violation appears. A failing proper prefix would already have been found at a shorter length, assuming deterministic SQL. Replay checks every recorded observation and the three outcomes. It does not repeat the minimality search.

With k operations and length d, at most (2k)^d fresh runs are needed at that length. Depth is capped at eight, runs at 5,000. `incomplete` means the budget ran out. `bounded_clean` rules out only eligible mixed failures through the completed depth. SQL errors abort the search. SQLite's progress handler interrupts long statements around one million virtual-machine steps.

This models sequential committed operations on one shared schema. Concurrent transactions, changing schemas, crashes and nondeterministic SQL are outside the guarantee. The database starts in memory, but trusted SQL can still access files.

[Service Weaver's stateful differential testing](https://www.vldb.org/pvldb/vol18/p2018-zhu.pdf) and [CockroachDB's mixed-version framework](https://github.com/cockroachdb/cockroach/blob/master/pkg/cmd/roachtest/roachtestutil/mixedversion/README.md) address related rollout risks. This small experiment isolates a specific counterexample class with matched controls, bounded shortest-word search and three replayable traces.

## Can one routing rule prevent every observed loss?

Run `python3 rollword.py handoffs demo.json --depth 4`. The two-credit
failure suggests forbidding a transition from old to new. The reverse route
fails too. Across 28 runs there are six distinct first-failing prefixes.
Just two replayable traces suffice to disprove every single handoff ban.

A ban is a tuple of previous operation, previous client, next operation and
next client. For each failing prefix, collect its adjacent client changes.
A single ban blocks every such prefix exactly when it occurs in the
intersection of these sets. The report retains a witness whenever the
intersection shrinks. Extract any entry in `evidence` and use `replay` to
check it. A zero failure count means no ban is needed within the bound.
An incomplete search withholds the policy. This assumes a forbidden route
is excluded, with no retry or fallback to another client.

### Forking a populated starting database

For many requests against the same seeded database, append `--fork` to
`handoffs`. It runs the initialization script once and uses SQLite's
[backup API](https://sqlite.org/backup.html) to clone the main database to
a fresh connection per route. Every request still gets its own commit and
foreign key checks. This is opt-in. Use it for deterministic schemas with
all state in the committed main database. Temporary or attached tables and
open transactions are rejected. Keep the default for connection-local state
such as PRAGMAs, `last_insert_rowid()`, changes counters or custom functions.
See the [catalog import benchmark](../benchmarks/storage/) for a case where
an old replacement can delete a new client's child record.
