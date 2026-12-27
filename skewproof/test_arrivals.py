import unittest
from random import Random

from arrivals import optimize, simulate

from skewproof import DEMO
from skewproof import simulate as dense


def reference(case, start, delay):
    todo = [q[:] for q in case["arrivals"]]
    next_tick = [0, 0]
    misses = [0, 0]
    last = attempts = 0
    for t in range(case["deadline"] + 1):
        if t % case["window"] == 0:
            tokens = case["capacity"]
        for i, q in enumerate(todo):
            if (
                not q
                or q[0] + start[i] > t
                or next_tick[i] > t
                or misses[i] > len(case["retry"])
            ):
                continue
            last = t
            attempts += 1
            if tokens:
                tokens -= 1
                q.pop(0)
                misses[i] = 0
                next_tick[i] = t + 1
            else:
                if misses[i] < len(case["retry"]):
                    next_tick[i] = t + case["retry"][misses[i]] + delay[i]
                misses[i] += 1
    left = sum(map(len, todo))
    return left, case["deadline"] + 1 if left else last, attempts


class ReleasedJobs(unittest.TestCase):
    def test_random_against_discrete_clock(self):
        rng = Random(701)
        for _ in range(300):
            arrivals = [
                sorted(rng.choices(range(21), k=rng.randint(1, 10))) for _ in range(2)
            ]
            case = DEMO | {
                "arrivals": arrivals,
                "window": rng.randint(1, 8),
                "capacity": rng.randint(1, 4),
            }
            s = rng.randrange(3), rng.randrange(3)
            d = rng.randrange(5), rng.randrange(5)
            self.assertEqual(simulate(case, s, d), reference(case, s, d))

    def test_dense_limit_matches_prior_semantics(self):
        for a in range(1, 6):
            for b in range(1, 6):
                case = DEMO | {"arrivals": [[0] * a, [0] * b]}
                for row in optimize(case)["audit"]:
                    self.assertEqual(
                        row["score"],
                        dense(DEMO, (a, b), row["starts"], row["delay"])["score"],
                    )

    def test_validation(self):
        for q in [[], [[0], [1, 0]], [[False], [0]], [[], [0]]]:
            with self.assertRaises(ValueError):
                optimize(DEMO | {"arrivals": q})
