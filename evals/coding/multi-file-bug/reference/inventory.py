from decimal import Decimal


class Inventory:
    """Stores the unit price (a Decimal) of each SKU. add(sku, price) registers a SKU; price_of(sku) returns its price
    and raises KeyError for an unknown SKU."""

    def __init__(self):
        self._prices = {}

    def add(self, sku, price):
        self._prices[sku] = Decimal(str(price))

    def price_of(self, sku):
        return self._prices[sku]
