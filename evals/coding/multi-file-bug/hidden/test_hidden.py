import unittest
from decimal import Decimal
from inventory import Inventory
from pricing import line_total
from report import order_report

D = Decimal

class H(unittest.TestCase):
    def test_half_up_not_half_even(self):
        self.assertEqual(line_total(D("1.25"), 1, 10), D("1.13"))
        self.assertEqual(line_total(D("2.675"), 1), D("2.68"))
        self.assertEqual(line_total(D("0.125"), 1), D("0.13"))
    def test_half_up_when_even_neighbour_is_lower(self):
        self.assertEqual(line_total(D("0.035"), 1), D("0.04"))
        self.assertEqual(line_total(D("0.045"), 1), D("0.05"))
    def test_below_half_rounds_down(self):
        self.assertEqual(line_total(D("1.004"), 1), D("1.00"))
        self.assertEqual(line_total(D("0.994"), 1), D("0.99"))
    def test_quantity_multiplies_before_rounding(self):
        self.assertEqual(line_total(D("0.333"), 3), D("1.00"))
        self.assertEqual(line_total(D("0.105"), 10), D("1.05"))
    def test_discount_half_up(self):
        self.assertEqual(line_total(D("9.99"), 1, 15), D("8.49"))  # 8.4915
        self.assertEqual(line_total(D("10.05"), 1, 5), D("9.55"))  # 9.5475
        self.assertEqual(line_total(D("0.50"), 1, 25), D("0.38"))  # 0.375
    def test_full_discount_and_zero_qty(self):
        self.assertEqual(line_total(D("5.00"), 2, 100), D("0.00"))
        self.assertEqual(line_total(D("5.00"), 0), D("0.00"))
    def test_result_is_decimal_with_two_places(self):
        r = line_total(D("2"), 3); self.assertIsInstance(r, Decimal); self.assertEqual(str(r), "6.00")
    def test_negative_quantity_rejected(self):
        with self.assertRaises(ValueError): line_total(D("1.00"), -1)
    def test_negative_quantity_rejected_in_report(self):
        inv = Inventory(); inv.add("w", "1.00")
        with self.assertRaises(ValueError): order_report(inv, [("w", -2)])
    def test_report_sums_rounded_lines(self):
        inv = Inventory(); inv.add("a", "0.125"); inv.add("b", "0.125")
        r = order_report(inv, [("a", 1), ("b", 1)])
        self.assertEqual(r["total"], D("0.26"))  # 0.13 + 0.13, not round(0.25)
    def test_report_empty_order(self):
        r = order_report(Inventory(), []); self.assertEqual(r, {"lines": [], "total": D("0.00")})
