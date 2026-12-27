# The Order of Addition

You have a log of vectors and their sums. The implementation that produced it is gone. Could one fixed addition tree have produced **all** of them?

Run `python3 roundpanel.py demo`, or save this panel as `panel.json` and run `python3 roundpanel.py panel.json`.

```json
[{"x":[1e16,-1e16,1,1,1],"sum":3},{"x":[1,2,3,4,5],"sum":15}]
```

Six of the 14 possible parenthesizations fit. If you recover the machine, give it `[2**54, 0, 0, -2**54, 1]`. A result of zero leaves trees 5, 6 and 8. One leaves 9, 11 and 13. Any other result falsifies the model. Tree leaves are zero-based input indices. Each pair means add its two children. Partition keys are Python hexadecimal floats, preserving the sign of zero.

## What is proved

* Every ordered full binary tree has one root split. Enumerating both subintervals recursively covers each tree once. Each observation yields a bit mask of matching trees.
* If the intersection is empty, scan row subsets by increasing size. The first empty intersection has minimum cardinality. Each drop witness fits all other rows **in that core**. Row indices start at zero.
* Otherwise, for multiple survivors, try all placements of a cancelling pair ±2⁵⁴ and one unit among positive zeros. Minimize the largest output partition, keeping the first strict improvement. A null probe means no split within this family.

Use 1–16 records of equal width 2–8. JSON numbers are converted to finite binary64 before evaluation. Write `-0.0` to preserve negative zero. Assume ordinary Python float addition, fixed leaf order and no widened accumulators. A changing kernel, reordering or lossy logs may invalidate these assumptions. Worst case is 429 trees, 65,535 row subsets and 336 probes.

[FPRev](https://arxiv.org/abs/2411.00442) actively queries an implementation to recover accumulation order. This experiment starts with passive observations and can explain when they contradict one another. The suggested follow-up is optional.

Run `python3 -m unittest` here for a three-way contradiction whose pairs all fit.

## Which observations could be wrong?

Use `python3 roundpanel.py panel.json --repair` to list every smallest set of row indices whose removal restores consistency. The usual conflict core answers a different question. It proves that at least one row in the core must go. Removing one member may leave a second contradiction elsewhere.

Each tree determines its full set of mismatches. Any deletion that makes this tree fit must contain that set. Hence the distinct smallest mismatch sets are exactly the minimum repairs. Each comes with all trees that would fit. Repeated observations count separately. The solver never changes the file or decides which instrument actually failed. The output for an already consistent panel is unchanged.

### Ask which record was wrong

```sh
python3 roundpanel.py contradiction.json --repair
```

The [four-record panel](contradiction.json) has three explanations. Discarding row 0 admits seven trees, row 2 admits three and row 3 admits two. Splitting the twelve trees six against six can leave **all three explanations** alive. The recommended audit instead splits them seven against five. Zero implicates row 0 alone. One leaves either row 2 or row 3.

The audit minimizes the worst remaining number of deletion sets, breaking ties by the worst remaining tree count. Each branch of `by_answer` maps zero-based **indices into minimum_repairs** to surviving tree IDs. This assumes an accurate follow-up measurement and the minimum possible number of bad historical records. A reply absent from the map rules out those assumptions jointly. A null probe means the bounded family could improve neither objective.

## Count larger panels with C++17

The optional [interval engine](native/intervals.hpp) handles **2–37 columns** and up to 32 observations. It answers a narrower question than the Python enumerator. How many ordered addition trees explain every recorded sum, and can we replay one? Use the original command for tree-by-tree inspection, conflict cores, repair sets and next-probe design at widths up to eight.

From this directory, compile with a C++17 compiler using ordinary binary64 arithmetic. The adapter takes the path to a trusted executable. No third-party libraries are needed.

```sh
build=$(mktemp -d)
c++ -std=c++17 -O2 -fno-fast-math native/count.cpp -o "$build/count"
python3 native.py --engine "$build/count" small.json
python3 native.py --engine "$build/count" stress.json
c++ -std=c++17 -O2 -fno-fast-math native/tests.cpp -o "$build/tests"
"$build/tests"
python3 native/differential.py --engine "$build/count"
```

| Controlled fixture | Ordered trees represented | Compatible trees | Distinct root signatures | Stored interval signatures | Child pairs combined |
|---|---:|---:|---:|---:|---:|
| [4 rows × 8 columns](small.json) | 429 | 4 | 103 | 370 | 527 |
| [2 rows × 37 columns](stress.json) | 11,959,798,385,860,453,492 | 442,367,799,377,597,853 | 1,624 | 46,291 | 689,928 |

Both fixtures place large cancelling operands among small integers and record the results of splitting each interval recursively at its floor midpoint. The table measures combinatorial coverage. `searched` counts the tree shapes represented by the dynamic program. `combinations` counts actual pairs of distinct child signatures visited. A combination adds one pair of binary64 values per observation. The large tree count can exceed signed 64-bit range. Use a JSON reader that preserves large unsigned integers exactly.

### Why merging trees is safe

For an interval, every parenthesization produces a vector of binary64 results, **one per row of the same panel**. Two trees with an identical vector can replace each other in every larger tree. Their multiplicities add. For a given split, each possible left tree combines with every right tree, so the two multiplicities multiply. Summing over all root splits counts each tree once. Computing counts independently for each row would lose the shared-tree constraint.

The C++ map key is the whole vector of result bits, preserving signed zero. One child pair per signature suffices to reconstruct a witness. Ascending split indices and lexicographic bit ordering pick a deterministic representative. The adapter transports each input as a 16-digit hexadecimal binary64 word, checks the total against the Catalan formula and replays the witness with Python float addition. It cannot independently prove the full compatible count from one witness.

The differential suite compares all matching counts and root signature counts against exhaustive enumeration on 114 small panels. A separate 37-column check forces the first and last pairs to be siblings. Contract those two pairs to get 35 leaves and exactly Catalan(34) solutions, an independent count without enumeration.

### Limits

Use IEEE binary64 round-to-nearest with ties to even, gradual underflow and no reassociation. The engine rejects the **entire panel** if any explored sum overflows, including a tree that would otherwise be ruled out. The Python enumerator permits overflow in intermediate sums, so use only finite intermediates for comparisons. Count arithmetic is checked. Catalan(36) fits an unsigned 64-bit integer and Catalan(37) does not.

Compression depends on the data. Distinct signatures can grow exponentially. The solver stops with an error at more than 100,000 signatures summed across all cells, or more than 2,000,000 combinations. The JSON adapter permits 128 KiB and limits the subprocess to 30 seconds. An error gives no compatibility verdict.

## Comparing archived kernels on the same vectors

If several systems processed the same input rows, compute every interval just once. The batch adapter accepts up to 32 target vectors. Each is a list of observed sums, one per input row. After building the executable above, save the following as `kernels.json`.

```json
{"inputs":[[10000000000000000,-10000000000000000,1],[1,2,3]],
 "targets":{"left":[1,6],"right":[0,6],"impossible":[2,6]}}
```

Run `python3 native.py --batch --engine "$build/count" kernels.json`. Each of the first two targets admits one distinct tree. The last has none. Each report repeats the shared work counters, so do not add those counters across targets. The adapter validates every nonempty target's representative tree independently. A kernel's outputs may fit an ordered tree by coincidence. The actual reduction algorithm remains unknown.


Each report includes `prefix_matches`. Item i counts trees explaining observations 0 through i, with the supplied row order preserved. An all-zero suffix pinpoints the first observation that rules out a common tree **given the earlier observations**. It does not establish that the new row was recorded incorrectly. The engine partitions root signatures by the first mismatch and takes cumulative suffix sums, without rebuilding the interval table.

## Real measurements

[Thirty-two years, twelve possible addition trees](field/) compares outputs from NumPy, PyTorch and two Python reducers on 384 NOAA monthly CO₂ means. It tests every chronological prefix against independent exhaustive vectorized arithmetic. The exhaustive baseline wins on these short rows. The archived sums replay in the native differential suite without installing either library.

When comparing independent groups, call `native.compare_panels([(inputs, targets), ...], engine)` to run up to eight panels in one launch. The results remain in request order. Each panel keeps its own state and combination limits, and the process releases each interval table before starting the next. A failure rejects the entire request. The adapter imposes a 30-second limit on the whole call.

### Many observations with at most twelve operands

Pass `--ranks` in place of `--batch` to the Python adapter or the compiled
program. The input format is identical. Dense mode returns total and
compatible tree counts, every prefix count and a witness. Interval-only
statistics about merged signatures are omitted. The general interval method
still serves widths through 37.

Each binary tree has the same rank on every row. Order trees by the number
of leaves under the left child, then by left and right subtree ranks. An
interval of length twelve has 58,786 trees, so a survivor list fits in
16-bit indices. Each row overwrites a contiguous table of interval values.
For each target, compact its rank list in place, retaining only exact bit
matches. Decode one surviving rank by reversing the Cartesian product.
The method uses one row of scratch space regardless of the length of the
panel. This trades away interval compression to avoid hashing or comparing
long signatures. [See the head-to-head measurement](field/).
