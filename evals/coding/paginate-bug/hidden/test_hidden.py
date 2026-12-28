import unittest
from pager import paginate

class H(unittest.TestCase):
    def test_zero_page_is_empty(self): self.assertEqual(paginate([1, 2, 3], 0, 2), [])
    def test_negative_page_is_empty(self): self.assertEqual(paginate([1, 2, 3], -1, 2), [])
    def test_tuple_input(self): self.assertEqual(paginate((1, 2, 3, 4), 2, 2), [3, 4])
    def test_size_zero(self): self.assertEqual(paginate([1, 2], 1, 0), [])
