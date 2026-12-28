import unittest
from pager import paginate

class T(unittest.TestCase):
    def test_first(self): self.assertEqual(paginate([1, 2, 3, 4, 5], 1, 2), [1, 2])
    def test_last_partial(self): self.assertEqual(paginate([1, 2, 3, 4, 5], 3, 2), [5])
    def test_beyond(self): self.assertEqual(paginate([1, 2, 3], 9, 2), [])
