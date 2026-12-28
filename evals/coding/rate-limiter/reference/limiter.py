import time


class RateLimiter:
    """Token-bucket rate limiter. RateLimiter(rate, burst, clock=time.monotonic): the bucket holds at most `burst` tokens and
    starts full; it refills continuously at `rate` tokens per second of `clock()` time, never above `burst` (fractional tokens
    accumulate). allow(n=1) returns True and removes n tokens if at least n are available, otherwise returns False and removes
    nothing. n=0 is always allowed. An n larger than `burst` can never succeed: return False without consuming anything.
    A negative n raises ValueError, and so do rate <= 0 or burst <= 0 in the constructor. `clock` is any zero-argument function
    returning seconds as a number; if it ever goes backwards, treat that as no time passing. Do not sleep or use threads."""

    def __init__(self, rate, burst, clock=time.monotonic):
        if rate <= 0 or burst <= 0:
            raise ValueError("rate and burst must be positive")
        self.rate = rate
        self.burst = burst
        self.clock = clock
        self._tokens = float(burst)
        self._last = clock()

    def _refill(self):
        now = self.clock()
        elapsed = max(0.0, now - self._last)
        self._tokens = min(float(self.burst), self._tokens + elapsed * self.rate)
        self._last = max(self._last, now)

    def allow(self, n=1):
        if n < 0:
            raise ValueError("n must not be negative")
        self._refill()
        if n > self.burst or self._tokens < n:
            return False
        self._tokens -= n
        return True
