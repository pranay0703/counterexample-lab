# Signals between measurements

Four experiments share two recorded workloads. The inputs and the associated inferences are deliberately separate. All checks run offline.

## A full day at The Battery

[NOAA CO-OPS](https://api.tidesandcurrents.noaa.gov/api/prod/) returned 240 verified six-minute water heights at [station 8518750, The Battery](https://tidesandcurrents.noaa.gov/stationhome.html?id=8518750), January 1, 2025 GMT. Heights are meters relative to mean lower low water. [The export](battery.csv) preserves every row and field. Only a trailing space at the end of the header was removed. The original SHA-256 was `6b97b487ed4e463e35957ff7780254ca395939abbeb39d083027cfe8a64c22f4`. Revisions to the NOAA archive may change the export. From this directory, check a fresh copy with

```sh
curl -fsS "$(python3 -c 'import inputs; print(inputs.SOURCE)')" | sed 's/ *$//' | cmp - battery.csv
```

[Projection code](inputs.py) checks timestamps, precision, verification flags and bounds. The experimental settings below are modeled. They have no operational or navigational meaning.

* **Exposure.** Split into four consecutive six-hour blocks of 60 readings each. Keep offsets 0, 10, 20, 30, 40, 50 and 59. Which one of the other 53 readings per block would most reduce uncertainty about time above sixteen equally weighted levels, 0 through 1,875 mm in 125 mm steps? Assume at most 80 mm change per six-minute tick. The maximum measured adjacent change was 72 mm. Only a piecewise-linear interpolation between recorded samples is known to satisfy the assumed continuous bound.
* **Outage.** Interpret the discrete run model as low water. Quantize heights to 150 mm bins, with a one-bin upward offset. Count consecutive ticks below 600 mm, meaning bins 0 through 4. Changes are limited to one bin per tick. For each of twenty nonoverlapping 12-tick blocks, provide only three rounded six-tick means starting at offsets 0, 3 and 6. The true sequence is withheld. NOAA supplies heights, not outages or the rounded reports.
* **Sumfork.** Compare the original CSV against a headerless export containing height and sigma with three decimal places, separated by semicolons. The fixed precision makes `1.397` ambiguous between 1.397 and 1397. Test both columns, both header assumptions, two encodings and two decimal conventions. Both inputs have sixteen potential questions. The sum is a checksum for assessing ambiguity, with no scientific interpretation.

## A trace from decoding Lighthouse measurements

[Archived stacks](profiles.json) record four CPython 3.14.5 operations on [the CNN fixture](../../scrapetwins/lighthouse/cnn.json). Read it as bytes or text, then serialize normally or with sorted keys. The [trace hook](https://docs.python.org/3/library/sys.html#sys.settrace) records calls and returns within Python's json modules, with a snapshot after each event while the stack is nonempty. Keep a line event when its zero-based position among recorded events is divisible by three, or by eight on the longer sorted-key path. Other line events are removed to fit the solver's bounded horizon. Regenerate on the same interpreter with `python3 inputs.py | cmp - profiles.json`.

One tick is one retained interpreter event. Native code time and wall time are excluded. The direct call graph and entry counts come from the full traces. Keep every third stack and ask which additional positions recover the hottest set of functions by top-frame ticks. Replay the policy on the hidden original and on every feasible history.
