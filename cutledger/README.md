# A Backup That Never Existed

**Could these tables ever have existed together?** Give Cutledger independent
logical exports, a known starting state and a transaction history. It finds
every commit boundary compatible with the copies. If there is no such boundary,
it identifies a smallest conflicting group of tables and generates a verified,
least-cost SQL replacement plan.

Run locally with Python 3.11+ and its standard SQLite module.

```sh
python3 cutledger.py demo
python3 cutledger.py my-export.json
python3 -m unittest
```

## Every pair agrees. The database never existed.

The demo tracks a document through three tables. Exactly two flags are active
after each commit, yet an asynchronous exporter records all three as active.
Cut 0 denotes the starting state.

| Exported table | Compatible cuts | Cost to copy again |
|---|---|---:|
| draft | 0, 2 | 2 |
| review | 0, 1 | 3 |
| live | 1, 2 | 9 |

Every pair has a common cut. All three together have none. Treating the first
and last appearances of draft as an interval would incorrectly accept cut 1.
Cutledger retains the gap. Its cheapest repair replaces draft with `(1, 0)`
at cut 1, costing 2. It executes the proposed statements against a second
in-memory copy of the **export** and compares all tables with the chosen cut.
Each entry in `repair.statements` contains `sql` and a positional `params` array.
Replay in order using `connection.execute(entry["sql"], entry["params"])`
within a transaction on a disposable copy. Bind parameters directly, preserving
floating-point values even when SQLite would round their decimal SQL literals.

## Try another history

Save the following as `my-export.json`. Both tables agree at cuts 0 and 2.
Change the copied count in `items` to 6 to expose a conflict.

```json
{
  "tables": {
    "items": {"columns": ["qty"], "initial": [[5]], "copied": [[5]], "cost": 7},
    "totals": {"columns": ["qty"], "initial": [[5]], "copied": [[5]]}
  },
  "transactions": [
    ["UPDATE items SET qty=6", "UPDATE totals SET qty=6"],
    ["UPDATE items SET qty=5", "UPDATE totals SET qty=5"]
  ]
}
```

Each inner list is a single atomic transaction. Use simple SQL identifiers,
ordered columns and JSON rows containing strings, finite real numbers,
signed 64-bit integers or null. Row order is immaterial. Duplicate counts and
storage classes matter. The replay schema uses columns without affinity,
constraints, indexes or triggers. Use explicit values and deterministic SQL.
Each table has a positive integer recopy cost, defaulting to 1.

For every candidate cut the mismatching tables are exactly those that must be
replaced. Summing their costs and choosing the lowest total is optimal for
whole-table replacements with additive costs and historical data available.
Ties prefer the latest cut. The minimum conflict is the first empty intersection
in increasing order of subset size, breaking ties by sorted names. If a table
never appears, it alone is sufficient evidence. Conflict search is exponential
in table count. Each intersection uses integer bit masks over commit indices.

## Scope

This is a model of **logical** exports, assuming a complete ordered history.
A match establishes compatibility, never proof of when a copy was made.
Review generated SQL within this model only. Replaying it against a production
schema could destroy data. Use trusted fixtures. SQLite authorizer and size
limits are safeguards for local experiments, not a security sandbox.

The CLI accepts up to 1 MB of JSON, 16 tables, 32 columns per table, 128
commits and 64 DML statements per commit. There is a cumulative two-million
character budget on replayed cell representations, a SQLite VM instruction budget,
and additional SQLite length and page limits. SQL functions are allowlisted.
Binary data, live WAL reconstruction and schema changes are outside scope.

[SQLite's backup API](https://www.sqlite.org/backup.html) creates coherent
snapshots. [RAMP transactions](https://www.bailis.org/papers/ramp-sigmod2014.pdf)
address fractured reads during operation. Cutledger asks a retrospective
question about independently collected tables and computes an exact conflict
and repair against a supplied history.

## What does one more commit of freshness cost?

The demo's `frontier` has two entries. Spend 2 to restore cut 1, or spend 3
to restore cut 2. Cut 0 costs 9 and loses to both. Read the list from left
to right and choose the first entry within your maximum tolerated number of
commits behind. A backward scan retains only strictly cheaper alternatives.
Only the chosen minimum-cost target includes executable replacement statements.

```sh
python3 cutledger.py demo > repair.json
python3 cutledger.py demo --verify repair.json
```

The checker regenerates the plan from your trusted history. It compares the
submitted SQL as data and executes only its own generated statements on a
fresh in-memory export. It also recomputes dominance pairwise and finds the
smallest group of tables whose mismatches cover all cuts. The output names
every compatible cut after omitting each member of that conflict, restricted
to the remaining members. These are concrete witnesses of why each member
matters. The replay and verifier share SQLite and the same typed bag model.

The verification command accepts report files up to 32 MB. A large patch
with many repeated statements can exceed this limit even if its source fits.

## Sparse writes and full replay

During each transaction a [SQLite authorizer](https://www.sqlite.org/c3ref/set_authorizer.html)
records every table targeted for writing. Cached statements are disabled so
a repeated statement is prepared and authorized again. Only the affected
table bags need refreshing. A declared write that changes zero rows is safe
to refresh too. Each saved cut owns a shallow copy of the row-list mapping.
The scanner replaces a whole list when a table changes. It still charges
the byte budget for unchanged rows. Report verification always performs a
full scan. The [public history benchmark](../benchmarks/storage/) also
checks every match against a separate integer reconstruction.
