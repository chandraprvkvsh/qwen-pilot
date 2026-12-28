import unittest
from limiter import RateLimiter

class Clock:
    def __init__(self, t=0.0): self.t = t
    def __call__(self): return self.t

class H(unittest.TestCase):
    def test_refill_math(self):
        c = Clock(); rl = RateLimiter(2, 10, clock=c)
        self.assertTrue(rl.allow(10)); self.assertFalse(rl.allow())
        c.t = 1.5; self.assertTrue(rl.allow(3)); self.assertFalse(rl.allow())
    def test_burst_cap(self):
        c = Clock(); rl = RateLimiter(1, 3, clock=c)
        self.assertTrue(rl.allow(3)); c.t = 100.0
        self.assertTrue(rl.allow(3)); self.assertFalse(rl.allow())
    def test_cap_applies_while_idle_from_start(self):
        c = Clock(); rl = RateLimiter(5, 2, clock=c); c.t = 50.0
        self.assertTrue(rl.allow(2)); self.assertFalse(rl.allow())
    def test_fractional_tokens_accumulate(self):
        c = Clock(); rl = RateLimiter(0.5, 1, clock=c)
        self.assertTrue(rl.allow()); c.t = 1.0; self.assertFalse(rl.allow()); c.t = 2.0; self.assertTrue(rl.allow())
    def test_fraction_not_lost_across_denied_calls(self):
        c = Clock(); rl = RateLimiter(0.25, 1, clock=c)
        self.assertTrue(rl.allow())
        for t in (1.0, 2.0, 3.0): c.t = t; self.assertFalse(rl.allow())
        c.t = 4.0; self.assertTrue(rl.allow()); self.assertFalse(rl.allow())
    def test_denied_call_does_not_consume(self):
        c = Clock(); rl = RateLimiter(1, 3, clock=c)
        self.assertTrue(rl.allow(2)); self.assertFalse(rl.allow(2)); self.assertTrue(rl.allow(1))
    def test_denied_call_does_not_double_count_elapsed_time(self):
        c = Clock(); rl = RateLimiter(1, 10, clock=c)
        self.assertTrue(rl.allow(10)); c.t = 2.0; self.assertFalse(rl.allow(3)); c.t = 3.0
        self.assertTrue(rl.allow(3)); self.assertFalse(rl.allow())
    def test_n_greater_than_burst_false_without_consuming(self):
        c = Clock(); rl = RateLimiter(1, 3, clock=c)
        self.assertFalse(rl.allow(4)); self.assertTrue(rl.allow(3))
    def test_n_greater_than_burst_never_succeeds_even_after_long_wait(self):
        c = Clock(); rl = RateLimiter(10, 3, clock=c); c.t = 1000.0
        self.assertFalse(rl.allow(4)); self.assertTrue(rl.allow(3))
    def test_n_zero_allowed_and_free(self):
        c = Clock(); rl = RateLimiter(1, 1, clock=c)
        self.assertTrue(rl.allow(0)); self.assertTrue(rl.allow(1)); self.assertTrue(rl.allow(0)); self.assertFalse(rl.allow(1))
    def test_negative_n_raises_and_does_not_change_state(self):
        c = Clock(); rl = RateLimiter(1, 2, clock=c)
        with self.assertRaises(ValueError): rl.allow(-1)
        self.assertTrue(rl.allow(2)); self.assertFalse(rl.allow())
    def test_bad_constructor_args(self):
        for rate, burst in ((0, 1), (-1, 1), (1, 0), (1, -2)):
            with self.assertRaises(ValueError): RateLimiter(rate, burst)
    def test_clock_going_backwards_is_no_time(self):
        c = Clock(10.0); rl = RateLimiter(1, 2, clock=c)
        self.assertTrue(rl.allow(2)); c.t = 5.0; self.assertFalse(rl.allow()); c.t = 10.0; self.assertFalse(rl.allow())
        c.t = 11.0; self.assertTrue(rl.allow()); self.assertFalse(rl.allow())
    def test_nonzero_start_time(self):
        c = Clock(1000.0); rl = RateLimiter(1, 1, clock=c)
        self.assertTrue(rl.allow()); self.assertFalse(rl.allow()); c.t = 1001.0; self.assertTrue(rl.allow())
    def test_default_clock_is_monotonic(self):
        rl = RateLimiter(0.0001, 1); self.assertTrue(rl.allow()); self.assertFalse(rl.allow())
    def test_independent_instances(self):
        c = Clock(); a = RateLimiter(1, 1, clock=c); b = RateLimiter(1, 1, clock=c)
        self.assertTrue(a.allow()); self.assertTrue(b.allow())
