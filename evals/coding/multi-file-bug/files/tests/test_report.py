import unittest
from decimal import Decimal
from inventory import Inventory
from report import order_report

class T(unittest.TestCase):
    def setUp(self):
        self.inv = Inventory(); self.inv.add("w", "1.25"); self.inv.add("g", "2.50")
    def test_no_discount(self):
        r = order_report(self.inv, [("w", 2), ("g", 1)])
        self.assertEqual(r["total"], Decimal("5.00"))
    def test_discounted_total(self):
        r = order_report(self.inv, [("w", 1), ("g", 1)], 10)
        self.assertEqual(r["lines"], [("w", Decimal("1.13")), ("g", Decimal("2.25"))])
        self.assertEqual(r["total"], Decimal("3.38"))
    def test_unknown_sku(self):
        with self.assertRaises(KeyError): order_report(self.inv, [("nope", 1)])
