# Six Rows to Reproduce a Slow Query

A query still returns the right rows after an index is removed. How small can its reproduction get before the performance problem disappears?

```sh
python3 query_rehearsal.py demo > result.json
python3 query_rehearsal.py --replay result.json
python3 query_rehearsal.py listing.json
python3 -m unittest
```

The [example](listing.json) asks for all book prices. The answer contains two integer nines and one text nine. Keeping only those three books preserves the answer but loses the regression threshold. Some *unrelated* listings must survive.

On SQLite 3.50.4 the covering index takes 20 measured VM steps and a scan takes 44. Reducing ten listings to six preserves both query plans and leaves a difference of 12 steps, above the threshold of 10. Of the 638 smaller subsets, 609 change the answer and 29 lose the required difference. The first accepted six-row fixture contains three books, a pot, a bag and a box.

## What is measured

Each subset is loaded into independent in-memory databases with the baseline and candidate indexes. Each configuration runs twice from scratch, with prepared statement caching disabled. The solver requires identical repeated measurements. It aborts on SQL errors or instability instead of silently counting an unmeasured subset as a rejection.

* Compare the **multiset** of result rows, preserving duplicates and SQLite storage classes. REALs use hexadecimal float strings, BLOBs use hexadecimal bytes. Ordering is ignored.
* Retain the full ordered rows returned by `EXPLAIN QUERY PLAN` separately for each configuration. Physical plan shapes may differ between the two configurations. Each must match its own original.
* Register a progress handler at interval one around execution and fetching. Count callbacks, including any invoked during preparation. Candidate minus baseline must be at least `min_step_delta`. This instrument measures VM progress, **not elapsed time**. SQLite builds differ. The replay command rejects version changes and compares the new measurements against the saved reduced result.

The search preserves input order within each table, visiting subsets by count and then by table name and zero-based row index. It records the first failed requirement per subset in `audit`. Every size below the winner is exhausted. The winning size stops at the first success. Ties can have different equally small fixtures. Replay checks the reduced run only. Rerun the original input to check minimality.

## Input and limits

Use Python 3.11+ with SQLite. Supply a **trusted**, deterministic, side-effect-free SELECT on the declared tables, with no clock access, random functions or dependence on external state. The database uses query-only mode during measurement. This is no sandbox.

Copy the example's shape. Each table lists bare column names without type affinity and positional rows. JSON strings become TEXT, integers become signed 64-bit INTEGER, decimal numbers become finite REAL, null remains NULL, and `{"blob":"ff00"}` represents binary data. Each index is a table and an ordered list of column names. Indexes get deterministic names by position. Automatic SQLite indexes remain enabled. Fresh inserts can reassign rowids.

The search allows four tables, 12 columns per table, ten total input rows (1,024 subsets), four indexes per configuration, 4,096 characters per SELECT and 4 KiB per input string or BLOB. Each measured execution allows 50,000 progress calls and at most 256 rows with a 64 KiB budget for encoded cell tags and values. Files are limited to 2 MB.

[APOLLO](https://www.vldb.org/pvldb/vol13/p57-jung.pdf) studies regression detection and query reduction. [SQLancer](https://github.com/sqlancer/sqlancer/blob/main/docs/QueryPlanGuidance.md) explores query plan diversity. This experiment fixes the query and searches **row subsets** under simultaneous answer, plan and work constraints.

## Audit a reduction against the source

```sh
python3 query_rehearsal.py demo > report.json
python3 query_rehearsal.py demo --verify report.json
```

A reduced fixture can replay perfectly even if it contains extra rows or an
edited query. Give the checker your **trusted original** as the first argument.
It builds every smaller row selection from that source using integer masks,
then checks the first admissible selection at the reported size, including
the tie break, typed measurements and exclusion histogram. SQL embedded in
the report is compared as data. Only the trusted source runs. The checker
shares the SQLite measurement path and acceptance rules with the reducer,
so both depend on the same engine version and build.

### Which rows can be proved necessary before measuring?

A narrow shortcut recognizes a single plain column selected from one
untyped table with a text equality predicate. Losing any hit changes the
answer size, even for duplicate output values. Count these subsets directly
under `answer`. All other candidates still run twice per configuration.
An aggregate, DISTINCT, LIMIT, collation or unrecognized syntax falls back
to the unrestricted search. Verification always remeasures every rejected
candidate up to the winning selection. The [public catalog comparison](../benchmarks/storage/)
includes both the earlier full search and a deletion-based reducer.
