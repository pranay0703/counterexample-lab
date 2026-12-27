# Which Backports Can Ship Together?

**Can two branches be safe at their tips yet unsafe to backport together?** Run one deterministic check on every pair of commits after the common base. Each pair must first pass the same check in isolation.

```sh
python3 mergegrid.py demo
python3 mergegrid.py scan --timeout 15 /path/to/repo feature-a feature-b -- python3 verify.py
python3 mergegrid.py pair /path/to/repo LEFT_SHA RIGHT_SHA -- python3 verify.py
python3 -m unittest
```

Use Python 3.11+ and Git 2.38+ with a complete, local repository. The command runs directly in a fresh snapshot. Use an external absolute path to hold the check constant across versions. Exit 0 for success, 1 for the specific regression, and another value for an inconclusive check. A timeout also means unknown. Test harness errors returning 1 can produce false positives.

## Reading a result

The demo creates two independent settings, each advanced through four revisions. The compatibility check rejects settings 1/3, 3/1 and 3/3. Rows and columns follow the branch histories from oldest to newest. The bottom-right pair passes.

```text
             b1  b2  b3  b4
         a1   .   .   X   .
         a2   .   .   .   .
         a3   X   .   X   .
         a4   .   .   .   .
```

The zero-based observed frontier is `[[0,2],[2,0]]`. Neither pair has a different failing pair at an equal or earlier position on **both** branches. The failure at [2,2] is dominated yet belongs to a separate four-neighbor island. Use the corresponding entries from `rows` and `columns` as the two IDs for `pair` while the source commits are still available. Demo commits live only for the demo.

### What can an incomplete scan establish?

`frontier_bounds.guaranteed` contains observed failures that remain on the frontier even if every unresolved cell fails. `frontier_bounds.possible` lists each cell that could be on a frontier in at least one completion. Different possibilities may require mutually incompatible completions. An unresolved point can qualify precisely when no observed failure already precedes it on both axes. To see this, mark that point as failing and let every other unresolved point pass.

This sensitivity analysis treats conflict, blocked and unknown cells as hypothetical independent binary choices. A blocked row might actually need repair before any pair can be tested. A conflict may never yield a merge. The bounds keep the recorded cells and known outcomes fixed and say nothing about whether those completions can be realized in Git. With full coverage both bounds equal the observed frontier.

## Scope and cost

- The base must pass. A nonpassing individual commit blocks its row or column. A Git merge conflict, a blocked cell and an unknown result are recorded separately. Only observed failures contribute to the frontier. Missing cells could hide earlier failures or connect islands.
- A temporary Git repository borrows the source object database for reads. Git writes merge objects, indexes and working files in temporary storage. Checks have no checkout metadata. Source-local merge drivers, submodules and LFS hydration are outside this model.
- Use **trusted code only**. Snapshots provide no sandbox. Test commands inherit ordinary environment variables and can access the machine. Timeouts apply to the direct process.
- A full scan requires linear, diverging histories and at most 256 pairs. At most 1 + m + n + mn checks run serially. One tree is materialized per check, so budget for repository size. A single-pair replay evaluates the specified commits directly.

[Crystal](https://homes.cs.washington.edu/~mernst/pubs/speculative-merge-tr100301.pdf) investigated speculative merges. [Higher-order merge analysis](https://aip.ifi.uni-heidelberg.de/fileadmin/papers/2020/ICST2020-merge-conflicts-final.pdf) studies semantic interactions. This experiment asks for the complete bounded grid, its incomparable earliest failures and isolated recurrences even when tip tests pass.

## Which snapshots must leave a release matrix?

Suppose users can combine any published snapshot from one branch with any snapshot from the other. Withdrawing a snapshot removes its row or column. The underlying Git history stays intact.

```sh
python3 mergegrid.py demo > matrix.json
python3 deferrals.py matrix.json > plan.json
```

With unit costs the demo needs two withdrawals. Supply `--weights costs.json` mapping **every** commit ID to a nonnegative integer. The default covers every nonpassing result. With `--observed` only known failures require coverage. Check the separate `inconclusive` list before interpreting that weaker plan.

A minimum cut solves weighted bipartite vertex cover. Source-to-row and column-to-sink capacities are withdrawal costs. Every required pair has a row-to-column arc more expensive than removing everything. A minimum cut therefore removes one endpoint of every required pair. After max flow, source descendants must stay on the source side in every minimum cut, and sink ancestors must stay on the sink side. The smallest and largest such source sides both give minimum cuts. This classifies each withdrawal as forced, optional or never, even at zero cost. Optional choices can depend on each other. The objective minimizes cost alone. A zero-cost withdrawal may be optional even if the snapshot has no failures, and an optimal plan can withdraw an entire side.

These are individual published **snapshots**. Dropping a commit from a branch and rebuilding descendants changes their bytes and requires new checks.

### Audit a plan without solving again

```sh
python3 deferrals.py matrix.json --verify plan.json
```

Supply the same weights and policy flags you used to create the plan. Each positive charge attaches to a required pair. Its two endpoints must each have capacity for it. Because every cover pays for at least one endpoint of each pair, the total charge is a lower bound. Matching this bound proves optimality. The verifier propagates implications of equality and constructs two opposite optimal completions to check every optional label. It never calls the flow optimizer.

## When removing an entire side is useless

The [public release experiment](../benchmarks/releases/withdrawals.py) uses
16 FastAPI versions and 12 Starlette versions. Exactly 22 of 192 pairs
satisfy the declared Starlette requirement. With unit costs the unconstrained
minimum removes all 12 Starlette versions. A real compatibility policy may
require at least one known pair to survive.

Protect each accepted pair in turn. Give its endpoints a price of one more
than the total ordinary price. Removing every other release is feasible,
so an optimum cannot remove either protected endpoint. Unit-cost withdrawals
now range from 20 to 26. A second policy prices each release at one plus the
number of accepted partners. Its optimum ranges from 50 to 68. Both are
modeled prices. Metadata agreement says nothing about test results or the
rest of the dependency graph. The benchmark isolates the deferral solver,
excluding Git and package installation.

| Cost of 22 decisions, median | Mergegrid | NetworkX Edmonds–Karp | NetworkX preflow-push |
|---|---:|---:|---:|
| Unit | 3.715 ms | 8.909 ms | 13.853 ms |
| Partner count plus one | 4.418 ms | 10.447 ms | 14.156 ms |

[Recorded timings](../benchmarks/releases/withdrawals-arm64.json) use
24 balanced method permutations after a warmup, including graph construction.
NetworkX computes [minimum cut value](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.flow.minimum_cut_value.html).
Mergegrid additionally constructs a withdrawal set, membership classification
and a charge certificate. Only the objective is compared across methods.
A separate test enumerates protected Starlette subsets and verifies each
certificate. [Reproduction details](../benchmarks/releases/).
