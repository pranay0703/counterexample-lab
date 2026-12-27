"""Plan timers for two independent arrival-to-wake intervals without enumerating clocks."""


def timer_cost(a, b, latest):
    """Find minimum cost for independent lane timers of widths one and two.

    Both lanes report nonnegative integer durations measured backward from
    wake. The smaller duration must be at most latest. The timers cost two
    and one units respectively. Return the population and minimum price.
    """
    if type(latest) is not int or latest < 0:
        raise ValueError("expected nonnegative integer wake bound")
    for lo, hi in (a, b):
        if type(lo) is not int or type(hi) is not int or not 0 <= lo <= hi:
            raise ValueError("expected ordered nonnegative integer intervals")

    def lane(interval, other):
        # Across the edge d -> d+1 the order changes if the other duration
        # equals d (leaving a tie) or d+1 (entering a tie). The tie must
        # itself be feasible, so only its range [lo, hi] matters.
        lo = max(interval[0], other[0])
        hi = min(interval[1], other[1], latest)
        if hi < lo:
            return 0
        first = max(interval[0], lo - 1)
        last = min(interval[1] - 1, hi)
        if last < first:
            return 0
        # A width-two bucket separates only odd-to-even crossings.
        return 1 if first == last and first % 2 else 2

    def width(pair):
        return pair[1] - pair[0] + 1

    def beyond(pair):
        return max(0, pair[1] - max(latest, pair[0] - 1))

    count = width(a) * width(b) - beyond(a) * beyond(b)
    return count, lane(a, b) + lane(b, a) if count else None
