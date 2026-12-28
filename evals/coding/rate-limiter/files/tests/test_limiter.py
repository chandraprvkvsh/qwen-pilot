import unittest
from limiter import RateLimiter

class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t

class T(unittest.TestCase):
    def test_starts_full_then_denies(self):
        c = Clock(); rl = RateLimiter(1, 2, clock=c)
        self.assertTrue(rl.allow()); self.assertTrue(rl.allow()); self.assertFalse(rl.allow())
    def test_refills_over_time(self):
        c = Clock(); rl = RateLimiter(1, 1, clock=c)
        self.assertTrue(rl.allow()); self.assertFalse(rl.allow())
        c.t = 1.0; self.assertTrue(rl.allow())
    def test_allow_n(self):
        c = Clock(); rl = RateLimiter(1, 5, clock=c)
        self.assertTrue(rl.allow(3)); self.assertFalse(rl.allow(3)); self.assertTrue(rl.allow(2))
