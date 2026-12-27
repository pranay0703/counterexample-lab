import unittest
from unittest.mock import patch

from measure import compare
from test_measure import demo

from query_rehearsal import reduce_fixture, required_keys, verify


class ProjectionProof(unittest.TestCase):
    def test_duplicate_hits_and_full_audit(self):
        data = demo()
        mandatory = required_keys(data, compare(data))
        self.assertEqual(mandatory, {("listings", i) for i in (0, 3, 6)})
        with patch("query_rehearsal.compare", wraps=compare) as calls:
            result = reduce_fixture(data)
        self.assertLess(calls.call_count, 64)
        self.assertEqual(result, reduce_fixture(data, prune=False))
        self.assertEqual(verify(data, result)["status"], "verified")

    def test_do_not_infer_bag_membership_for_other_queries(self):
        for query in [
            "SELECT DISTINCT price FROM listings WHERE category='book'",
            "SELECT count(*) FROM listings WHERE category='book'",
            "SELECT price FROM listings WHERE category='book' COLLATE NOCASE",
            "SELECT price FROM listings WHERE category='book' LIMIT 1",
            "SELECT price FROM listings WHERE category='book' OR price=4",
        ]:
            data = demo() | {"query": query}
            self.assertFalse(required_keys(data, compare(data)))

    def test_mixed_storage_classes_and_nulls(self):
        spec = demo()
        spec["tables"]["listings"]["rows"] = [
            [x, 9] for x in ["1", 1, 1.0, None, {"blob": "31"}]
        ]
        spec["query"] = "SELECT price FROM listings WHERE category = '1';"
        self.assertEqual(required_keys(spec, compare(spec)), {("listings", 0)})
