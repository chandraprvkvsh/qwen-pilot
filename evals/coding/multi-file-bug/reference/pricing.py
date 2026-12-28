from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def line_total(unit_price, qty, discount_pct=0):
    """Return the total price of `qty` units at `unit_price` (a Decimal) after a percentage discount (0-100),
    as a Decimal rounded to whole cents. Money rounding is half-up: 1.125 becomes 1.13 and 2.675 becomes 2.68.
    A negative `qty` raises ValueError. A `qty` of 0 gives Decimal("0.00")."""
    if qty < 0:
        raise ValueError("qty must not be negative")
    gross = unit_price * qty
    net = gross * (Decimal(100) - Decimal(str(discount_pct))) / Decimal(100)
    return net.quantize(CENT, rounding=ROUND_HALF_UP)
