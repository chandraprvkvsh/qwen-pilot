from decimal import Decimal

from pricing import line_total


def order_report(inventory, order, discount_pct=0):
    """Build a report for `order`, a list of (sku, qty) pairs, using prices from `inventory` (an Inventory).
    Return {"lines": [(sku, line_total), ...], "total": Decimal}, where each line total comes from
    pricing.line_total(price, qty, discount_pct) and "total" is the sum of those already-rounded line totals.
    An unknown SKU raises KeyError."""
    lines = []
    total = Decimal("0.00")
    for sku, qty in order:
        amount = line_total(inventory.price_of(sku), qty, discount_pct)
        lines.append((sku, amount))
        total += amount
    return {"lines": lines, "total": total}
