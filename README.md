# Counterexample Lab

[![Verify experiments](https://github.com/pranay0703/counterexample-lab/actions/workflows/check.yml/badge.svg)](https://github.com/pranay0703/counterexample-lab/actions/workflows/check.yml)

**Twenty executable experiments in software correctness.** Each starts with evidence that looks convincing until you ask what else could have produced it.

A backup contains three tables. Each table matches the transaction log at two points. Every pair of tables agrees on a possible backup time.

| Export | Before writes | After write 1 | After write 2 |
|---|:---:|:---:|:---:|
| Draft matches | ✓ | | ✓ |
| Review matches | ✓ | ✓ | |
| Live matches | | ✓ | ✓ |

**The database never existed.** No column has three checks. [Run the reconstruction](cutledger/) to find the least expensive table to recopy and test the repair in a second SQLite database.

## Try it locally

Use Python 3.11+ with SQLite and zlib. The Git experiment also needs Git 2.38+. Demos run offline, one at a time, with no package installation.

```sh
git clone https://github.com/pranay0703/counterexample-lab.git
cd counterexample-lab
python3 lab.py list                         # catalog and command names
python3 lab.py demo                         # one result per experiment
python3 lab.py demo storage                 # one track
python3 cutledger/cutledger.py demo         # SQL and bound parameters
python3 lab.py demo measurements --json     # full reports for scripts
```

Each directory has its own CLI, example inputs, tests and discussion of related work. Use trusted inputs only. Some experiments run Git snapshots, build commands or SQL. Temporary directories and in-memory databases provide no sandbox.

## Storage

| Experiment | What you can reproduce |
|---|---|
| [A Backup That Never Existed](cutledger/) | Reconstruct every possible commit boundary and verify a minimum-cost repair. |
| [Recovering a Two-Slot Save](save_recovery/) | Two crashes show the same pointer but require opposite reads. Find a flush schedule and recovery table that work together. |
| [Two Credits, One Balance](rollword/) | Both versions work alone. Routing one credit to each loses a credit from the read path. Replay all three histories. |
| [Six Rows to Reproduce a Slow Query](query_rehearsal/) | Shrink a ten-row SQLite case while preserving both plans, duplicate rows, storage types and a VM-step regression. |
| [What the Snapshot Forgot](suffixstate/) | Two orders look identical until shipment. One extra bit preserves the new model’s response to every continuation. |

## Releases

| Experiment | What you can reproduce |
|---|---|
| [Which Backports Can Ship Together?](mergegrid/) | Green tips hide three failing pairs. Price the cheapest withdrawals and independently verify which releases must be deferred. |
| [Same Files, Different Price](buildbraid/) | The final sources are identical. One edit order displays $4, the other $7. Compare both to a clean build. |
| [Two Packets, One Dictionary](wirecaps/) | Reversing a dictionary changes sizes from 6 and 8 bytes to 7 and 7 on zlib 1.2.12. Only one order fits both frames. |
| [How Much Must Two Editors Share?](intenttags/) | Every pair of constraints has an allowed answer. Two tags still cannot work. Verify the three-tag decoder and its lower bound. |
| [Reconstructing a Sum](roundpanel/) | A perfectly balanced floating-point probe can leave every suspect record in play. A seven-to-five split eliminates at least one. |

## Timing

| Experiment | What you can reproduce |
|---|---|
| [After the Watermark](watermarks/) | Only four of 56 delivery orders keep all records. Choose two ordering constraints that preserve those four. |
| [What Held Up Checkout?](join_timing/) | Two services log simultaneous replies. Nine clock alignments fit. Two cheap timers distinguish both winners and a tie. |
| [Retrying in Lockstep](skewproof/) | Two clients finish alone but stall together. Choose deterministic retry delays against every modeled startup skew. |
| [Four Calendars, Three Invitations](tzprobe/) | Three recurring meetings identify four archived time-zone rule releases. A fourth meeting tells you nothing new. |
| [The Last Connection](connections/) | Waiting for news costs two ticks against perfect information. Announcing the same news two ticks later raises the cost to eight. |

## Measurements

| Experiment | What you can reproduce |
|---|---|
| [What the Sampler Missed](stack_samples/) | Six call histories fit the same profile. Three adaptive stack inspections do the work of four fixed ones. |
| [The Histogram After a Restart](scrapetwins/) | Identical readings hide opposite latency verdicts. Compare monitoring budgets across 625 histories. |
| [Before You Quote the Total](sumfork/) | Five valid CSV interpretations give four totals. Two questions settle the amount. |
| [Time Above the Line](exposure/) | Recover the most informative reading of a continuous signal. Even the least helpful reply narrows the score range from width 13 to 9. |
| [Did the Meter Go Dark?](outage/) | Among 5,564 histories matching four rounded averages, exactly one hides an eight-tick outage. |

## Check the evidence

```sh
python3 lab.py test                       # all project suites
python3 lab.py test timing                # or one track
python3 -m unittest discover -s checks    # external CLI and replay tests
```

The experiments use established methods including dynamic programming, minimum cuts, partition refinement and differential testing. Each minimum or impossibility claim depends on its stated input model. The scenarios are controlled examples, with [archived time-zone data](tzprobe/fixtures/NOTICE) in the calendar experiment. Several run real Git, SQLite and zlib operations. The SQLite experiment measures VM steps under the recorded build. Wall-clock performance can vary.

Code and examples were developed with AI assistance and reviewed by separate agents. A useful counterexample includes the input, command, observed output and the assumption it contradicts.
