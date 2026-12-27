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

A new reading y splits one gap in two. The sum of the two uncertainties is piecewise linear in y. Its maximum occurs at a feasible endpoint, at a threshold or where a clipped term reaches zero. For each half-gap and level z, uncertainty as a function of y is a tent centered on z. Its radius is the half-gap duration times L minus the distance of the known endpoint from z. A nonpositive radius gives no uncertainty. For a positive radius, add weight/L to the derivative at each shoulder and subtract twice that rate at the center. Sort the events together with the two feasible endpoints, then integrate the derivative once. This accounts for **every real response** in O(k log k) rational operations per time for k weighted levels, including coincident events.

The planner breaks ties in favor of the largest worst-case reply and then, between candidate times, the earliest timestamp. It reintegrates both extreme waveforms at its chosen reply and verifies the predicted width. Tests compare the sweep against direct integration on a quarter-step grid and exact fractional corners.

### Input and scope

Supply 2–128 increasing `[time, value]` samples, a positive `slope` and 1–16 `[threshold, positive weight]` levels. Optional `candidates` contains 1–64 unmeasured interior times. Use fixed decimals, integers or quoted fractions such as `"1/3"`. Output numbers are exact rational strings. Inconsistent sample pairs are rejected. The optimization is over the supplied times. Readings are exact and there is no physical floor, noise or prior distribution.

The envelopes apply [Lipschitz extension theory](https://people.math.ethz.ch/~lang/rect_notes.pdf). [Level-set estimation](https://proceedings.mlr.press/v151/mason22a.html) studies which points cross a threshold. This experiment instead minimizes worst-case ambiguity in a weighted duration integral.

The implementation can defer division by the common slope until after
integrating the derivative. Integer telemetry therefore needs no fractions
inside the sweep. On extremal waveforms every segment has absolute slope
L. For integer and half-integer heights the calculator adds doubled
vertical lengths above each level, then divides once by 2L. General
rational waveforms retain direct time-domain integration. Compare both
methods on [NOAA water-height observations](../benchmarks/signals/).

### Batch ranking for integer telemetry

The [Python batch sweep](exposure.py) computes the original contribution
of each level once per gap. A level with zero uncertainty in that gap
can be skipped for every split. Any admissible extra observation can
only shrink the set of possible signals.

For repeated integral workloads, [integer.cpp](integer.cpp) offers an
optional C++17 kernel. The maximum is attained at an endpoint or at
one of the weighted levels. A shoulder of a tent only increases the
derivative. A rightmost interior maximum requires a decrease. Testing
those centers directly avoids sorting the shoulders. This version
takes quadratic work in the number of relevant levels, at most sixteen.

```sh
build=$(mktemp -d)
c++ -std=c++17 -O3 -shared -fPIC integer.cpp -o "$build/integer.so"
python3 - "$build/integer.so" <<'PY'
import json, sys
from integer import IntegerPlanner
rank = IntegerPlanner(sys.argv[1])
print(rank(json.load(open("example.json"))))
PY
```

Load only a library you trust. The adapter accepts strictly increasing
integer samples and strictly increasing candidate times lying in open
gaps. Absolute times, heights and thresholds are at most 1,000,000.
Positive slopes and weights cannot exceed 100,000. The maximum
slope-scaled score is bounded by 16 × 100,000 × 2,000,000 × 100,000,
which fits in signed 64 bits. Each result is (time, lowest reply,
highest reply, worst reply, **slope times guaranteed gain**). Divide
the last field by slope to get the exact gain. The regular CLI retains
its rational API and requires no native library.
