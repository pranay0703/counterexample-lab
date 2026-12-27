# Release workload inputs

The [frozen compatibility matrix](pypi.json) is a projection of the
[PyPI JSON API](https://docs.pypi.org/api/json/). Read the unconditional
Starlette dependency from each FastAPI 0.100.0 through 0.115.0 minor
release (patch zero). For each Starlette minor from 0.27 through 0.38,
select the highest non-prerelease, non-postrelease version with at least
one file and no yanked files. Use `packaging` to evaluate the specifiers.
Only version strings, constraints and matches are retained. The API can
change as releases are added or yanked. No package under test is installed.

Run these commands from this directory. The first needs curl, packaging 26.2 and
network access. The offline solver comparison uses NetworkX 3.6.1. The tests
use Python 3.11+ and its standard library.

```sh
python3 project.py | cmp - pypi.json
python3 withdrawals.py
python3 -m unittest
```

Measurements use one ARM64 Mac and CPython 3.14.5. After one warmup each
[driver](trials.py) cycles through every method permutation equally often.
Input preparation and equality checks fall outside the timer. See the
[withdrawal plan](../../mergegrid/#when-removing-an-entire-side-is-useless)
and [packet replay](../../wirecaps/#can-a-shorter-dictionary-fit-more-messages)
for the different measurement boundaries.

## Other release comparisons

* `python3 pins.py` checks [eleven simulated offline repair policies](../../intenttags/#can-an-offline-pin-be-repaired-without-sending-both-versions)
  on the same release data with a NetworkX lower bound.
* `python3 packets.py` and `python3 budgets.py` check
  [raw DEFLATE choices](../../wirecaps/#can-a-shorter-dictionary-fit-more-messages)
  and pricing using the public USGS projection. Python 3.14 also reports a
  secondary Zstandard frame-size control.
* `python3 preprocess.py` compares [fresh and cloned starts](../../buildbraid/#branching-from-independent-starts)
  on real source changes with deliberately varied build rules. This takes
  a full Git checkout and the documented POSIX build tools.
* `python3 provision.py --check` independently prices every ordered
  dictionary against the 143 USGS messages. Compare [single installation
  and per-batch delivery](../../wirecaps/#what-if-the-receiver-installs-one-dictionary-for-the-entire-run)
  on zlib 1.2.12. Omit `--check` to regenerate on another version.
* `python3 flow_batch.py` compares [all protected pairs in one batch](../../mergegrid/#protect-every-passing-pair-in-one-batch)
  with a nested-set scan and two batched SciPy flow methods. The archive
  used NumPy 2.5.2 and SciPy 1.18.1 with `PYTHONHASHSEED=0`.
