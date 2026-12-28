import unittest
from intervals import merge

class T(unittest.TestCase):
    def test_overlap(self): self.assertEqual(merge([(1, 3), (2, 6)]), [(1, 6)])
    def test_unsorted_disjoint(self): self.assertEqual(merge([(8, 9), (1, 2)]), [(1, 2), (8, 9)])
    def test_empty(self): self.assertEqual(merge([]), [])
    def test_single(self): self.assertEqual(merge([(4, 4)]), [(4, 4)])
