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
