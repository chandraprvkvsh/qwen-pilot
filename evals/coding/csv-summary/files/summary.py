def summarise(path):
    """Read a CSV file with a header row and return {column: {"count": int, "mean": float, "min": float, "max": float}}
    for every column whose non-blank values are ALL numeric. Blank cells are skipped (not counted). Columns with any
    non-numeric value, or with no values at all, are left out. Quoted fields may contain commas. Use only the standard library."""
    raise NotImplementedError
