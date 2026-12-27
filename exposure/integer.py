"""Resident C++ adapter for batches of ordered integer candidate times."""

import ctypes
from itertools import chain
from pathlib import Path

Word = ctypes.c_int64
PTR = ctypes.POINTER(Word)


def checked(value):
    if type(value) is not int or abs(value) > 1_000_000:
        raise ValueError("expected an integer within ±1,000,000")
    return value


def pairs(values):
    if any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in values):
        raise ValueError("expected pairs")
    return (Word * (len(values) * 2))(*map(checked, chain.from_iterable(values)))


class IntegerPlanner:
    """Load a trusted, locally compiled kernel once for repeated rankings."""

    def __init__(self, library):
        self.rank = ctypes.CDLL(str(Path(library).resolve())).rank_integer
        self.rank.argtypes = [
            PTR,
            ctypes.c_int,
            PTR,
            ctypes.c_int,
            Word,
            PTR,
            ctypes.c_int,
            PTR,
        ]
        self.rank.restype = ctypes.c_int

    def __call__(self, spec):
        points = spec["samples"]
        levels = spec["levels"]
        times = spec["candidates"]
        n, k, m = len(points), len(levels), len(times)
        if not (2 <= n <= 128 and 1 <= k <= 16 and 1 <= m <= 64):
            raise ValueError("invalid dimensions")
        x = (Word * m)(*map(checked, times))
        out = (Word * (4 * m))()
        code = self.rank(
            pairs(points), n, pairs(levels), k, checked(spec["slope"]), x, m, out
        )
        if code:
            raise ValueError(f"invalid integer ranking input (code {code})")
        return [(t, *out[4 * i : 4 * i + 4]) for i, t in enumerate(times)]
