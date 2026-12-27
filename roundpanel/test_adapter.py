import unittest

from native import encode, verify


class AdapterTests(unittest.TestCase):
    def test_signed_zero(self):
        self.assertEqual(
            encode([{"x": [-0.0, 0], "sum": -0.0}]),
            "1 2\n8000000000000000 0000000000000000 8000000000000000\n",
        )

    def test_reject_nonfinite_and_bad_widths(self):
        for values in [[float("nan"), 1], [False, 1], [1] * 38, [1]]:
            with self.assertRaises(ValueError):
                encode([{"x": values, "sum": 0}])

    def test_replay_leaf_order_counts_and_bits(self):
        panel = [{"x": [-0.0, -0.0], "sum": -0.0}]
        valid = {"postfix": [0, 1, -1], "searched": 1, "compatible_count": 1}
        self.assertEqual(verify(panel, valid), (0, 1))
        for patch in [
            {"postfix": [1, 0, -1]},
            {"postfix": [False, 1, -1]},
            {"postfix": [0, 1, 2]},
            {"compatible_count": 0},
            {"compatible_count": True},
            {"searched": 2},
        ]:
            with self.assertRaises(ValueError):
                verify(panel, valid | patch)
        with self.assertRaisesRegex(ValueError, "failed independent replay"):
            verify([panel[0] | {"sum": 0.0}], valid)

    def test_batch_rejects_bad_dimensions(self):
        from native import compare_kernels

        for invalid in (
            {},
            {"": [3]},
            {"a": []},
            {"b": [3, 3]},
            {"v": [False]},
            {str(i): [3] for i in range(33)},
        ):
            with self.assertRaises(ValueError):
                compare_kernels([[1, 2]], invalid, "must-not-launch")
