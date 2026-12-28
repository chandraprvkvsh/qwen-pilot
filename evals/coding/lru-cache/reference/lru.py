from collections import OrderedDict


class LRUCache:
    """Least-recently-used cache. LRUCache(capacity); get(key) returns the value or None and marks the key most recently used;
    put(key, value) inserts or updates (updating also marks it most recently used) and evicts the least recently used key
    when the size would exceed capacity. A capacity of 0 stores nothing. len(cache) is the number of stored keys."""

    def __init__(self, capacity):
        self.capacity, self._d = capacity, OrderedDict()

    def get(self, key):
        if key not in self._d:
            return None
        self._d.move_to_end(key)
        return self._d[key]

    def put(self, key, value):
        if self.capacity <= 0:
            return
        self._d[key] = value
        self._d.move_to_end(key)
        while len(self._d) > self.capacity:
            self._d.popitem(last=False)

    def __len__(self):
        return len(self._d)
