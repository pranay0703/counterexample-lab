# What storage history can you throw away?

Five experiments use actual Git changes, USGS records, commits to LMDB and
calls to CPython's newline decoder. They measure bounded decisions on those
inputs. The export schedule, index removal, client migration and power-loss
policies are controlled interventions.

| Batch | Candidate median | Other methods | Matched result |
|---|---:|---|---|
| [Git index export](../../cutledger/) | 1.369 ms | SQLite full scan 4.207 ms | Every cut, conflict, tradeoff and repair statement |
| [15 query reductions](../../query_rehearsal/) | 7.077 ms | Complement deletion 61.066 ms, exhaustive 1,361.518 ms | Size of each accepted reproduction |
| [252 client routes](../../rollword/) | 12.429 ms | Fresh SQL seeds 58.382 ms | Entire report including failures and witnesses |
| [Two root recovery models](../../save_recovery/) | 0.309 ms | NumPy 0.556 ms | Full set of minimal plans, counts, costs and mandatory flushes |
| [Three decoder upgrades](../../suffixstate/) | 0.165 ms | automata-lib 0.433 ms | Minimum tag counts globally and at each old state |

[Raw measurements](macos-arm64.json) include the environment, facts used to
construct each batch and all wall-clock samples. One warmup per runner precedes
six measured rounds for query reduction and twelve for the other projects.
Every runner permutation occurs equally often. The timer covers a complete
in-process batch, excluding input projection, imports, setup checks and final
answer comparison. Every runner invocation is checked. The full-scan and
fresh-seed controls isolate an implementation choice in the same program.
The other three include independent algorithms with the shared components
described below. These numbers measure one machine and one workload per row.

## Reproduce

Use CPython 3.13 or 3.14 with SQLite. From the repository root, use a
disposable environment to keep the optional packages separate.

```sh
envdir=$(mktemp -d)
python3 -m venv "$envdir"
"$envdir/bin/python" -m pip install numpy==2.5.2 automata-lib==9.2.0 lmdb==3.0.0
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
nice -n 10 "$envdir/bin/python" benchmarks/storage/run.py > storage.json
```

Add `--check` for a single correctness pass or `--only cutledger` to
select one experiment. With full Git history add `--check-git` to re-extract
the directory counts. The ordinary test suite needs no additional packages.
SQLite query plans and VM work can vary by build. Recompute comparisons
within a single build.

## Inputs and controls

**Git.** [The extractor](revisions.py) reads all 96 first-parent commits
through [ddacaed](https://github.com/pranay0703/counterexample-lab/commit/ddacaedb6d62381275b5814fe5cae44adc8204e0).
It counts added minus removed text lines per directory, ignoring binary
diffs, retaining the 15 most frequently touched areas and pooling the rest.
The [snapshot](changes.csv) contains no names of contributors or messages.
Replay each revision as a transaction updating counters in 16 SQLite tables.
Copy those tables at evenly spaced revisions in directory rank order. A
separate integer prefix sum checks all compatible cuts. The sparse scan
refreshes 138 table images across 97 boundaries instead of 1,552. No cut
explains all the copies. At unit cost, six recopies recover cut 42.

**Catalog.** [The import scenarios](catalog.py) reuse all 149 earthquake
records from the [USGS projection and source notes](../../watermarks/catalog/).
The reduction task takes successive groups of ten plus the final nine.
Ask for the event IDs in the most frequent network per group, breaking ties
by first appearance. Remove the covering index and retain at least six extra
SQLite VM steps, unchanged result bags and both query plans. All solvers
call the same measurement code. Our complement-deletion implementation
uses [delta debugging](https://www.debuggingbook.org/html/DeltaDebugger.html)
and aims at one-row minimality. It reaches the same sizes here without
proving a global minimum. The faster exact method rules out subsets missing
any necessary hit. It still checks all candidates that can preserve the bag.

**Rollout.** Initialize an actual in-memory SQLite database with all 149
events, then replay revision imports for the first three IDs with retries.
The old writer uses [REPLACE](https://www.sqlite.org/lang_conflict.html).
The new writer updates in place, records a child row and acknowledges that
metadata. A later replacement of the same ID triggers a cascading deletion.
Of the 252 routes of lengths two and three, 33 exhibit a first violation
under mixed clients. Changing the old writer to update in place removes
all 33. Each route starts from a fresh schema or a [SQLite backup](https://sqlite.org/backup.html).
This is a constructed migration, independent of USGS software.

**Recovery.** [The recorder](metapages.py) creates a temporary
[LMDB](https://github.com/LMDB/lmdb/blob/mdb.master/libraries/liblmdb/mdb.c)
database and commits the same records in batches of 40, 40, 40 and 29. It
reads both page transaction IDs, checks the format and checks the latest
ID against the database API. The reader expects a 64-bit little-endian
version-one layout and uses the actual page size. Only the observed metadata
rotation enters the crash model. Each publication permits three hypothetical
flushes, one per slot or both. Showing the transaction IDs permits 1,296 of
4,096 plans. Hiding them behind identical labels permits none. Both solvers
use the same crash generator. NumPy constructs a plan-by-crash matrix
instead of packed integers. The model omits data pages, OS and device
behavior. It makes no finding about LMDB's durability.

**Decoding.** [The decoder driver](newlines.py) learns transitions directly
from [CPython's IncrementalNewlineDecoder](https://docs.python.org/3/library/io.html#io.IncrementalNewlineDecoder)
with translation enabled, covering LF, CR, CRLF, ordinary text and flush.
It checks all 3,125 length-five histories against fresh decoders. The old
snapshot has only the pending-CR flag. Reporting all seen styles, mixed
styles or any style requires 8, 5 and 2 tags respectively. The independent
[automata-lib Hopcroft minimizer](https://caleb531.github.io/automata/api/fa/class-dfa/)
receives a DFA with extra symbols to query the observable output. The timer
includes this construction and conversion to per-snapshot counts. The lab
compiler additionally returns an executable table and a collision witness.
The comparison concerns the complete adapters for these three small machines.
