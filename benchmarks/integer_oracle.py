"""Check the wide cancellation fixture using unbounded integer arithmetic."""

from collections import Counter
from functools import cache
from math import comb


def nearest(n):
    """Round an integer to 53 significant bits, breaking half ties toward even."""
    unit = 1 << max(0, abs(n).bit_length() - 53)
    q, r = divmod(n, unit)
    if r * 2 > unit or (r * 2 == unit and q % 2):
        q += 1
    return q * unit


def distribution(panel):
    """An integer-only oracle for the bounded *integer* stress fixture.

    All inputs in this domain round exactly to finite binary64 with the
    nearest() rule. No subnormal, negative zero or overflow is possible.
    """
    size = len(panel[0]["x"])
    if not 2 <= size <= 37 or not 1 <= len(panel) <= 2:
        raise ValueError("only the one- and two-row integer fixtures are supported")
    for row in panel:
        if len(row["x"]) != size or any(
            type(x) is not int or abs(x) > 2**60 for x in [*row["x"], row["sum"]]
        ):
            raise ValueError("expected a rectangular integer fixture bounded by 2**60")
    columns = tuple(zip(*(map(nearest, row["x"]) for row in panel), strict=True))
    remaining = 2_000_000

    @cache
    def outcomes(start, end):
        nonlocal remaining
        if end == start + 1:
            return Counter({columns[start]: 1})
        result = Counter()
        for split in range(start + 1, end):
            left, right = outcomes(start, split), outcomes(split, end)
            remaining -= len(left) * len(right)
            if remaining < 0:
                raise ValueError("integer verification budget exceeded")
            for a, n in left.items():
                for b, m in right.items():
                    result[
                        tuple(nearest(x + y) for x, y in zip(a, b, strict=True))
                    ] += n * m
        return result

    root = outcomes(0, size)
    outcomes.cache_clear()
    total = sum(root.values())
    if total != comb(2 * size - 2, size - 1) // size:
        raise RuntimeError("integer oracle lost tree multiplicity")
    target = tuple(nearest(r["sum"]) for r in panel)
    return {
        "searched": total,
        "compatible_count": root[target],
        "root_signatures": len(root),
    }
