import csv


def summarise(path):
    """Read a CSV file with a header row and return {column: {"count": int, "mean": float, "min": float, "max": float}}
    for every column whose non-blank values are ALL numeric. Blank cells are skipped (not counted). Columns with any
    non-numeric value, or with no values at all, are left out. Quoted fields may contain commas. Use only the standard library."""
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return {}
    out = {}
    for i, name in enumerate(rows[0]):
        vals, ok = [], True
        for row in rows[1:]:
            cell = row[i].strip() if i < len(row) else ""
            if cell == "":
                continue
            try:
                vals.append(float(cell))
            except ValueError:
                ok = False
                break
        if ok and vals:
            out[name] = {"count": len(vals), "mean": sum(vals) / len(vals), "min": min(vals), "max": max(vals)}
    return out
