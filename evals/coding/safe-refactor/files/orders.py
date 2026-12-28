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
    n = 0
    for raw in orders:
        n += 1
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4 or len(parts) > 5:
            errors.append("line %d: expected 4 or 5 fields" % n)
            continue
        oid, cust, qty, price = parts[0], parts[1], parts[2], parts[3]
        coupon = parts[4] if len(parts) == 5 else ""
        try:
            qty = int(qty)
        except ValueError:
            errors.append("line %d: bad qty" % n)
            continue
        if qty <= 0:
            errors.append("line %d: bad qty" % n)
            continue
        try:
            price = float(price)
        except ValueError:
            errors.append("line %d: bad price" % n)
            continue
        if price < 0:
            errors.append("line %d: bad price" % n)
            continue
        disc = 0.0
        if coupon:
            c = coupon.upper()
            if c == "SAVE10":
                disc = 0.10
            elif c == "HALF":
                disc = 0.5
            else:
                errors.append("line %d: unknown coupon %s" % (n, coupon))
                continue
        if oid in seen:
            errors.append("line %d: duplicate id %s" % (n, oid))
            continue
        seen.add(oid)
        cust = cust.title()
        amount = round(qty * price * (1 - disc), 2)
        valid.append((oid, cust, amount))
        sums[cust] = sums.get(cust, 0.0) + amount
    by_customer = {}
    for k in sums:
        by_customer[k] = round(sums[k], 2)
    total = 0.0
    for v in valid:
        total += v[2]
    return {"valid": valid, "errors": errors, "by_customer": by_customer, "total": round(total, 2)}
