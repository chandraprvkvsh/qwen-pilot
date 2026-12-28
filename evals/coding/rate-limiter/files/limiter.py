import time


class RateLimiter:
    """Token-bucket rate limiter. RateLimiter(rate, burst, clock=time.monotonic): the bucket holds at most `burst` tokens and
    starts full; it refills continuously at `rate` tokens per second of `clock()` time, never above `burst` (fractional tokens
    accumulate). allow(n=1) returns True and removes n tokens if at least n are available, otherwise returns False and removes
    nothing. n=0 is always allowed. An n larger than `burst` can never succeed: return False without consuming anything.
    A negative n raises ValueError, and so do rate <= 0 or burst <= 0 in the constructor. `clock` is any zero-argument function
    returning seconds as a number; if it ever goes backwards, treat that as no time passing: remember the highest clock value seen, and time only counts once the clock exceeds it (a clock that goes back and then returns to its earlier value yields no tokens). Do not sleep or use threads."""
    pass
