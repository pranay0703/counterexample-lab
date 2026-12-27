# Time Above the Line

A monitor records 0 at minute 0, 0 at minute 10 and 2 at minute 13. Between samples the signal can move at most one unit per minute. Count one point per minute above 1 and an additional point per minute above 3. **How much exposure could the monitor have missed?** If one more reading is recoverable, which timestamp is worth retrieving?

```sh
python3 exposure.py demo
python3 exposure.py example.json
python3 -m unittest
```

The [example](example.json) admits scores from **1 to 14**. Pick minute 5. Even the most ambiguous possible answer reduces the width from 13 to 9. The report includes two continuous waveforms attaining the new limits under the same answer. For a single threshold, an adversary can always give a reading that preserves the full width. Try deleting the second threshold.

### Audit the calculation

The signal is any continuous real function with absolute slope bounded by L in the Lipschitz sense. In a gap of duration d, each endpoint imposes an upper and a lower cone. The two upper rays meet at the highest possible tent. The two lower rays meet at the lowest possible valley. Both curves are feasible on all gaps simultaneously. Positive weights let these same two curves maximize and minimize the total score. Integrate the straight segments strictly above each threshold, counting a plateau on the line as zero.

For a level z and endpoint values a and b, subtraction gives the uncertainty in duration

```text
max(0, d − (|a − z| + |b − z|) / L).
```

A new reading y splits one gap in two. The sum of the two uncertainties is piecewise linear in y. Its maximum occurs at a feasible endpoint, at a threshold or where a clipped term reaches zero. The planner evaluates all such corners for **every real response** at each supplied candidate time. It selects the earliest time among ties. The tests compare this calculation with direct integration on a grid containing the corners.

### Input and scope

Supply 2–128 increasing `[time, value]` samples, a positive `slope` and 1–16 `[threshold, positive weight]` levels. Optional `candidates` contains 1–64 unmeasured interior times. Use fixed decimals, integers or quoted fractions such as `"1/3"`. Output numbers are exact rational strings. Inconsistent sample pairs are rejected. The optimization is over the supplied times. Readings are exact and there is no physical floor, noise or prior distribution.

The envelopes apply [Lipschitz extension theory](https://people.math.ethz.ch/~lang/rect_notes.pdf). [Level-set estimation](https://proceedings.mlr.press/v151/mason22a.html) studies which points cross a threshold. This experiment instead minimizes worst-case ambiguity in a weighted duration integral.
