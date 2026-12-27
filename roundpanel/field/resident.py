"""Load an explicitly selected, trusted binary for repeated rank queries."""

import ctypes as ct
import math
from pathlib import Path

from native import verify

from roundpanel import number


def load(library):
    """Return a comparator with the same input and output as native.compare_ranks."""
    run = ct.CDLL(str(Path(library).resolve())).roundpanel_ranks
    run.argtypes = [
        ct.c_size_t,
        ct.c_size_t,
        ct.c_size_t,
        ct.POINTER(ct.c_double),
        ct.POINTER(ct.c_double),
        ct.POINTER(ct.c_uint64),
        ct.POINTER(ct.c_int32),
    ]
    run.restype = ct.c_char_p

    def compare(inputs, targets):
        if not isinstance(inputs, list) or not 1 <= len(inputs) <= 32:
            raise ValueError("expected 1..32 input rows")
        if not isinstance(targets, dict) or not 1 <= len(targets) <= 32:
            raise ValueError("expected 1..32 named targets")
        if not isinstance(inputs[0], list) or not 2 <= len(inputs[0]) <= 12:
            raise ValueError("expected 2..12 columns")
        m, n, k = len(inputs), len(inputs[0]), len(targets)
        if any(not isinstance(x, list) or len(x) != n for x in inputs):
            raise ValueError("inconsistent row widths")
        for name, target in targets.items():
            if not isinstance(name, str) or not name:
                raise ValueError("expected nonempty target names")
            if not isinstance(target, list) or len(target) != m:
                raise ValueError("expected one sum per input row")

        x = (ct.c_double * (m * n))(*(number(v) for row in inputs for v in row))
        y = (ct.c_double * (m * k))(*(number(v) for t in targets.values() for v in t))
        counts = (ct.c_uint64 * (m * k))()
        length = 2 * n - 1
        trees = (ct.c_int32 * (length * k))()
        error = run(m, n, k, x, y, counts, trees)
        if error is not None:
            raise ValueError(error.decode("ascii"))

        reports = {}
        for t, (name, sums) in enumerate(targets.items()):
            prefix = counts[t * m : (t + 1) * m]
            report = {
                "searched": math.comb(2 * n - 2, n - 1) // n,
                "compatible_count": prefix[-1],
                "prefix_matches": prefix,
                "postfix": trees[t * length : (t + 1) * length] if prefix[-1] else [],
            }
            panel = [{"x": row, "sum": v} for row, v in zip(inputs, sums, strict=True)]
            report["witness"] = verify(panel, report)
            del report["postfix"]
            reports[name] = report
        return reports

    return compare
