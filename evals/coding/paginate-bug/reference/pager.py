def paginate(items, page, size):
    """Return the items on the 1-based `page` with `size` items per page. Out-of-range pages give []."""
    if page < 1 or size < 1:
        return []
    start = (page - 1) * size
    return list(items[start:start + size])
