# Counterexample Lab

[![Verify experiments](https://github.com/pranay0703/counterexample-lab/actions/workflows/check.yml/badge.svg)](https://github.com/pranay0703/counterexample-lab/actions/workflows/check.yml)

**Twelve small programs for finding failures that ordinary checks miss.** Each searches a finite space and returns evidence you can inspect, such as a pair of Git commits, an event history, or a repair you can replay.

Take three tables from three exports. Every pair agrees on a possible point in the transaction log. **Could the whole database have existed?**

| Table | Before writes | After write 1 | After write 2 |
|---|:---:|:---:|:---:|
| draft matches | ✓ | | ✓ |
| review matches | ✓ | ✓ | |
| live matches | | ✓ | ✓ |

No column has three checks. [Cutledger](cutledger/) finds the contradiction, selects the cheapest table to recopy and tests the repair in a second SQLite database.

## Try it locally

Use Python 3.11+ with SQLite and zlib. Mergegrid also needs Git 2.38+. The demos run offline, one at a time, with no package installation.

```sh
git clone https://github.com/pranay0703/counterexample-lab.git
cd counterexample-lab
python3 lab.py demo                 # twelve one-line results
python3 cutledger/cutledger.py demo # the actual SQL repair and parameters
python3 lab.py test                 # run the test suites
```

Each directory is self-contained. Run `python3 NAME/NAME.py demo` for full JSON, or follow its README to supply your own inputs. Use trusted inputs only. In particular, Mergegrid and Buildbraid execute commands, and Rollword executes SQL. Temporary working directories provide no sandbox.

## What can fail between two good versions?

| Experiment | A result you can reproduce |
|---|---|
| [Mergegrid](mergegrid/) | Both branch tips pass together. Three isolated pairs of earlier commits fail. Map every pair and replay the earliest interactions. |
| [Rollword](rollword/) | Two credits pass on either client alone. Route one to each version and a credit disappears from the read path. |
| [Buildbraid](buildbraid/) | The same final source files display $4 or $7 depending on which file changed first. Compare both edit orders to a clean build. |
| [Cutledger](cutledger/) | Three tables pass every pairwise consistency check. One table replacement restores a common cut. |

## Which observation would settle the question?

| Experiment | A result you can reproduce |
|---|---|
| [Roundpanel](roundpanel/) | Six of fourteen addition trees explain two archived sums. One more vector splits the survivors three against three. Contradictory logs yield a minimum conflicting subset. |
| [TZprobe](tzprobe/) | Three recurring invitations distinguish four real time-zone database releases. A fourth invitation adds no information. |
| [Sumfork](sumfork/) | Five ways to parse three CSV records produce four totals. Two questions settle the sum without resolving every parsing choice. |
| [Scrapetwins](scrapetwins/) | Identical histogram readings hide opposite latency verdicts. Across 625 histories, two monitoring plans trade counters for fewer reads. |

## How little extra state or time is enough?

| Experiment | A result you can reproduce |
|---|---|
| [Suffixstate](suffixstate/) | Two histories look identical until a later shipment. One extra bit in the old snapshot preserves every future response of the new model. |
| [Intenttags](intenttags/) | Every pair of merge constraints agrees on some outcome. Two tags still cannot work. Compile a three-tag decoder and check the lower bound separately. |
| [Skewproof](skewproof/) | Two clients finish in isolation and stall together. Adding two ticks to one retry schedule and one to the other clears every modeled startup skew. |
| [Wirecaps](wirecaps/) | Reversing a dictionary changes packet sizes from 6 and 8 bytes to 7 and 7 on zlib 1.2.12. Only one order fits both limits. |

## What the results mean

Each experiment states its search space, assumptions, prior work and limits. “Smallest” always refers to the given model and objective. A bounded search cannot rule out failures beyond its horizon. The methods include established techniques such as partition refinement, set cover and differential testing. The experiments pair specific engineering questions with reproducible checks.

The examples use synthetic scenarios except for the [archived TZif files](tzprobe/fixtures/NOTICE). The Git, SQLite and compression experiments run real implementations locally. Code and examples were developed with AI assistance and reviewed by separate agents. Independent human replication and counterexamples are welcome.
