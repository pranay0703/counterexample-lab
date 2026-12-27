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

## What survives contact with real data?

[All twenty experiments now have comparative runs](benchmarks/RESULTS.md) using observed data, program traces or repository history. Each report separates what was recorded from what was modeled. Three examples show what the measurements can establish.

| Question | What the experiment found |
|---|---|
| [Which measurements reveal how a sum was computed?](roundpanel/field/) | For 32 years of NOAA measurements, **four years** suffice to rule out all 58,786 fixed ordered trees for the recorded PyTorch sums. NumPy needs 15 years to preserve its exact set of twelve possible trees. |
| [Can a monitoring dashboard tell how many requests were slow?](scrapetwins/lighthouse/) | Four Lighthouse recordings contain 945 requests. The simulated counters allow **162 to 416** requests over 150 ms. The actual count, hidden during optimization, was 298. Both the direct solver and HiGHS found the same bounds. |
| [Which records can arrive too late?](watermarks/catalog/) | Three methods agreed over **277,200** modeled orders of USGS updates. A larger case has 17,153,136 orders and just 343 Go states. A specialized formula beats the general solver on that case. |

[Reproduce the comparisons](benchmarks/#public-workloads) or inspect the raw trials in each report. The catalog supplies timestamps and Lighthouse supplies request durations. Delivery and monitoring policies are modeled. The arithmetic experiment checks compatibility with a fixed tree. Multiple implementations can produce the same observations.

## Three ways to scale an exact search

| Implementation | What gets merged | Result on a controlled input |
|---|---|---|
| [Go · event streams](watermarks/engine/) | Delivery prefixes with identical possible futures | Four producers, 48 events, eight possible sets of window totals. Exactly one quarter of all orders avoid dropping a record. |
| [C++17 · floating-point arithmetic](roundpanel/#count-larger-panels-with-c17) | Subtrees yielding identical binary64 results on every observation | Two 37-operand sums admit 442,367,799,377,597,853 common addition trees. Python independently replays a witness. |
| [Python · monitoring](scrapetwins/#scaling-beyond-enumeration) | Requests with identical counter increments between readings | 490 interval histograms suffice to analyze a 48-tick model with five choices per tick. |

On the smaller matched inputs, median end-to-end time fell from **150.56 to 3.10 ms** for delivery orders and **205.40 to 27.89 ms** for monitoring. These are eight paired runs on one Mac. [Inspect the inputs, timings, checks and limits](benchmarks/).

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
| [The Order of Addition](roundpanel/) | A perfectly balanced floating-point probe can leave every suspect record in play. A seven-to-five split eliminates at least one. |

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
| [Latency Across a Restart](scrapetwins/) | Identical readings hide opposite latency verdicts. Compare monitoring budgets across 625 histories. |
| [Before You Quote the Total](sumfork/) | Five valid CSV interpretations give four totals. Two questions settle the amount. |
| [Time Above the Line](exposure/) | Recover the most informative reading of a continuous signal. Even the least helpful reply narrows the score range from width 13 to 9. |
| [Did the Meter Go Dark?](outage/) | Among 5,564 histories matching four rounded averages, exactly one hides an eight-tick outage. |

## Check the evidence

```sh
python3 lab.py test                       # all project suites
python3 lab.py test timing                # or one track
python3 -m unittest discover -s checks    # external CLI and replay tests
python3 -m unittest discover -s watermarks/catalog  # public catalog and timing records
python3 benchmarks/toolchain.py           # optional Go and C++17 verification
python3 benchmarks/public_workloads.py    # NOAA, USGS and Lighthouse comparisons
python3 benchmarks/replay.py              # remaining 17 comparisons, full Git history
```

The experiments use established methods including dynamic programming, minimum cuts, partition refinement and differential testing. Each minimum or impossibility claim depends on its stated input model. The default demos are controlled examples, with [archived time-zone data](tzprobe/fixtures/NOTICE) in the calendar experiment. Several run real Git, SQLite and zlib operations. The SQLite experiment measures VM steps under the recorded build. Wall-clock performance can vary.

Code and examples were developed with AI assistance and reviewed by separate agents. A useful counterexample includes the input, command, observed output and the assumption it contradicts.
