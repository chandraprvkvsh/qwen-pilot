import unittest
from lru import LRUCache

class H(unittest.TestCase):
    def test_update_refreshes_and_does_not_grow(self):
        c = LRUCache(2); c.put("a", 1); c.put("b", 2); c.put("a", 10); c.put("c", 3)
        self.assertEqual(c.get("a"), 10); self.assertIsNone(c.get("b")); self.assertEqual(len(c), 2)
    def test_capacity_zero(self):
        c = LRUCache(0); c.put("a", 1); self.assertIsNone(c.get("a")); self.assertEqual(len(c), 0)
    def test_missing_key_none_and_falsy_values(self):
        c = LRUCache(2); c.put("z", 0); self.assertEqual(c.get("z"), 0); self.assertIsNone(c.get("nope"))
    def test_capacity_one(self):
        c = LRUCache(1); c.put("a", 1); c.put("b", 2); self.assertIsNone(c.get("a")); self.assertEqual(c.get("b"), 2)
