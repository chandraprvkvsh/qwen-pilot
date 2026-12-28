import unittest
from lru import LRUCache

class T(unittest.TestCase):
    def test_basic_eviction(self):
        c = LRUCache(2); c.put("a", 1); c.put("b", 2); c.put("c", 3)
        self.assertIsNone(c.get("a")); self.assertEqual(c.get("c"), 3); self.assertEqual(len(c), 2)
    def test_get_refreshes(self):
        c = LRUCache(2); c.put("a", 1); c.put("b", 2); c.get("a"); c.put("c", 3)
        self.assertEqual(c.get("a"), 1); self.assertIsNone(c.get("b"))
