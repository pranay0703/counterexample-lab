import unittest

from integer_oracle import distribution, nearest


class IntegerChecks(unittest.TestCase):
    def test_halfway_both_signs_and_binade_boundaries(self):
        for power in range(50, 61):
            for delta in range(-32, 33):
                for sign in (-1, 1):
                    value = sign * ((1 << power) + delta)
                    self.assertEqual(nearest(value), int(float(value)))

    def test_shared_shape(self):
        h = 1 << 54
        a = {"x": [h, -h, 1], "sum": 1}
        b = {"x": [1, h, -h], "sum": 1}
        self.assertEqual(distribution([a])["compatible_count"], 1)
        self.assertEqual(distribution([b])["compatible_count"], 1)
        self.assertEqual(
            distribution([a, b]),
            {"searched": 2, "compatible_count": 0, "root_signatures": 2},
        )

    def test_counts_all_shapes(self):
        r = distribution([{"x": [1] * 37, "sum": 37}])
        self.assertEqual(r["searched"], 11959798385860453492)
        self.assertEqual(r["compatible_count"], r["searched"])

    def test_reject_float_and_excessive_range(self):
        for value in (-0.0, True, 2**62):
            with self.assertRaises(ValueError):
                distribution([{"x": [1, value], "sum": 0}])
