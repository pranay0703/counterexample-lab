# Reconstructing a Sum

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
