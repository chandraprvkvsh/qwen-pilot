def paginate(items, page, size):
    """Return the items on the 1-based `page` with `size` items per page. Out-of-range pages give []."""
    start = page * size
    return list(items[start:start + size])
