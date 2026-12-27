# mergegrid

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

## Scope and cost

- The base must pass. A nonpassing individual commit blocks its row or column. A Git merge conflict, a blocked cell and an unknown result are recorded separately. Only observed failures contribute to the frontier. Missing cells could hide earlier failures or connect islands.
- A temporary Git repository borrows the source object database for reads. Git writes merge objects, indexes and working files in temporary storage. Checks have no checkout metadata. Source-local merge drivers, submodules and LFS hydration are outside this model.
- Use **trusted code only**. Snapshots provide no sandbox. Test commands inherit ordinary environment variables and can access the machine. Timeouts apply to the direct process.
- A full scan requires linear, diverging histories and at most 256 pairs. At most 1 + m + n + mn checks run serially. One tree is materialized per check, so budget for repository size. A single-pair replay evaluates the specified commits directly.

[Crystal](https://homes.cs.washington.edu/~mernst/pubs/speculative-merge-tr100301.pdf) investigated speculative merges. [Higher-order merge analysis](https://aip.ifi.uni-heidelberg.de/fileadmin/papers/2020/ICST2020-merge-conflicts-final.pdf) studies semantic interactions. This experiment asks for the complete bounded grid, its incomparable earliest failures and isolated recurrences even when tip tests pass.
