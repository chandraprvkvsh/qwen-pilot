_COUPONS = {"SAVE10": 0.10, "HALF": 0.5}


def _split_fields(line):
    """Return the stripped comma-separated fields of `line`, or None if there are not 4 or 5 of them."""
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 4 or len(parts) > 5:
        return None
    return parts


def _validate(n, parts, seen):
    """Check one line's fields. Return (error_message, None) for the first problem found, else (None, record)
    where record is (id, customer, qty, price, discount)."""
    oid, cust, qty, price = parts[0], parts[1], parts[2], parts[3]
    coupon = parts[4] if len(parts) == 5 else ""
    try:
        qty = int(qty)
    except ValueError:
        return "line %d: bad qty" % n, None
    if qty <= 0:
        return "line %d: bad qty" % n, None
    try:
        price = float(price)
    except ValueError:
        return "line %d: bad price" % n, None
    if price < 0:
        return "line %d: bad price" % n, None
    disc = 0.0
    if coupon:
        if coupon.upper() not in _COUPONS:
            return "line %d: unknown coupon %s" % (n, coupon), None
        disc = _COUPONS[coupon.upper()]
    if oid in seen:
        return "line %d: duplicate id %s" % (n, oid), None
    return None, (oid, cust.title(), qty, price, disc)


def _summarise(valid, errors, sums):
    """Build the final result dict from the valid records, errors and per-customer running sums."""
    by_customer = {k: round(v, 2) for k, v in sums.items()}
    total = 0.0
    for v in valid:
        total += v[2]
    return {"valid": valid, "errors": errors, "by_customer": by_customer, "total": round(total, 2)}


def process(orders):
    """Process raw order lines of the form "id,customer,qty,unit_price[,coupon]" and return
    {"valid": [(id, customer, amount), ...], "errors": [str, ...], "by_customer": {customer: total}, "total": float}.
    Behaviour (must be preserved exactly):
    - Lines are numbered from 1 over ALL input lines; blank lines and lines starting with '#' (after stripping) are skipped silently.
    - Fields are split on ',' and each is stripped. 4 or 5 fields are required, otherwise error "line N: expected 4 or 5 fields".
    - qty must parse with int() and be > 0, else "line N: bad qty"; unit_price must parse with float() and be >= 0, else "line N: bad price".
    - Coupon (optional, case-insensitive): SAVE10 is 10% off, HALF is 50% off; an empty coupon field means none;
      anything else gives "line N: unknown coupon X" with X as written (stripped).
    - A repeated id gives "line N: duplicate id ID" (the first valid line with that id wins; an id from an invalid line is not remembered).
    - customer is title-cased. amount = round(qty * unit_price * (1 - discount), 2). Only the first error found in a line is reported.
    - by_customer sums amounts per customer in order of first appearance, each rounded to 2 places at the end; total is round(sum of amounts, 2)."""

    valid = []
    errors = []
    seen = set()
    sums = {}
    for n, raw in enumerate(orders, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = _split_fields(line)
        if parts is None:
            errors.append("line %d: expected 4 or 5 fields" % n)
            continue
        error, rec = _validate(n, parts, seen)
        if error:
            errors.append(error)
            continue
        oid, cust, qty, price, disc = rec
        seen.add(oid)
        amount = round(qty * price * (1 - disc), 2)
        valid.append((oid, cust, amount))
        sums[cust] = sums.get(cust, 0.0) + amount
    return _summarise(valid, errors, sums)
