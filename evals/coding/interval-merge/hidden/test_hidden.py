import unittest
from intervals import merge

class H(unittest.TestCase):
    def test_touching_merges(self): self.assertEqual(merge([(1, 2), (3, 4)]), [(1, 4)])
    def test_touching_unsorted_chain(self): self.assertEqual(merge([(5, 6), (1, 2), (3, 4)]), [(1, 6)])
    def test_gap_of_one_does_not_merge(self): self.assertEqual(merge([(1, 2), (4, 5)]), [(1, 2), (4, 5)])
    def test_shared_endpoint(self): self.assertEqual(merge([(1, 3), (3, 5)]), [(1, 5)])
    def test_nested(self): self.assertEqual(merge([(1, 10), (2, 3), (4, 5)]), [(1, 10)])
    def test_nested_found_later(self): self.assertEqual(merge([(2, 3), (1, 10), (4, 5)]), [(1, 10)])
    def test_reversed_pair_raises(self):
        with self.assertRaises(ValueError): merge([(5, 1)])
    def test_reversed_pair_among_valid_raises(self):
        with self.assertRaises(ValueError): merge([(1, 2), (9, 3)])
    def test_lists_accepted_and_tuples_returned(self):
        r = merge([[3, 4], [1, 2]]); self.assertEqual(r, [(1, 4)]); self.assertIsInstance(r[0], tuple)
    def test_negative_numbers(self): self.assertEqual(merge([(-5, -3), (-2, 0)]), [(-5, 0)])
    def test_input_not_modified(self):
        data = [(5, 6), (1, 2)]; merge(data); self.assertEqual(data, [(5, 6), (1, 2)])
    def test_duplicates(self): self.assertEqual(merge([(1, 2), (1, 2)]), [(1, 2)])
    def test_idempotent(self):
        data = [(1, 2), (3, 4), (10, 12), (11, 20), (30, 31)]
        once = merge(data); self.assertEqual(merge(once), once); self.assertEqual(once, [(1, 4), (10, 20), (30, 31)])
    def test_accepts_generator(self): self.assertEqual(merge(iter([(1, 2), (2, 3)])), [(1, 3)])
