def merge(intervals):
    """Merge inclusive integer intervals. `intervals` is an iterable of (start, end) pairs (tuples or lists) of ints, in any order.
    Return a new list of (start, end) tuples sorted by start, with overlapping intervals combined. Because the bounds are inclusive
    integers, intervals that merely touch also merge: (1, 2) and (3, 4) become (1, 4). A nested interval is absorbed by the one
    containing it. A pair whose start is greater than its end, such as (5, 1), raises ValueError. An empty input returns [].
    The input is never modified, and merging the result again gives the same result."""
    raise NotImplementedError
