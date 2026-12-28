import unittest
from tokenizer import tokenize

N = lambda s: [("NUM", s)]

class H(unittest.TestCase):
    def test_exponent_negative(self): self.assertEqual(tokenize("1e-3"), N("1e-3"))
    def test_exponent_positive_and_upper(self):
        self.assertEqual(tokenize("2.5E+10"), N("2.5E+10")); self.assertEqual(tokenize("1e5"), N("1e5"))
    def test_leading_dot(self): self.assertEqual(tokenize(".5"), N(".5"))
    def test_trailing_dot(self): self.assertEqual(tokenize("3."), N("3."))
    def test_trailing_dot_then_op(self): self.assertEqual(tokenize("3.+1"), [("NUM", "3."), ("OP", "+"), ("NUM", "1")])
    def test_identifier_with_digits_and_underscores(self):
        self.assertEqual(tokenize("a1_b2"), [("ID", "a1_b2")]); self.assertEqual(tokenize("_tmp"), [("ID", "_tmp")])
    def test_e_without_digits_is_identifier(self):
        self.assertEqual(tokenize("2e"), [("NUM", "2"), ("ID", "e")])
        self.assertEqual(tokenize("2e+"), [("NUM", "2"), ("ID", "e"), ("OP", "+")])
    def test_number_then_identifier_no_space(self): self.assertEqual(tokenize("3x"), [("NUM", "3"), ("ID", "x")])
    def test_adjacent_operators(self):
        self.assertEqual(tokenize("2*-3"), [("NUM", "2"), ("OP", "*"), ("OP", "-"), ("NUM", "3")])
        self.assertEqual(tokenize("--1"), [("OP", "-"), ("OP", "-"), ("NUM", "1")])
    def test_minus_after_number_is_not_exponent_sign(self):
        self.assertEqual(tokenize("1-3"), [("NUM", "1"), ("OP", "-"), ("NUM", "3")])
    def test_power_and_division(self):
        self.assertEqual(tokenize("x^2/y"), [("ID", "x"), ("OP", "^"), ("NUM", "2"), ("OP", "/"), ("ID", "y")])
    def test_whitespace_kinds(self): self.assertEqual(tokenize("\t1\n+  2 "), [("NUM", "1"), ("OP", "+"), ("NUM", "2")])
    def test_empty(self): self.assertEqual(tokenize(""), []); self.assertEqual(tokenize("   "), [])
    def test_unknown_char_position(self):
        with self.assertRaises(ValueError) as cm: tokenize("12 + $")
        self.assertEqual(str(cm.exception), "unexpected character '$' at position 5")
    def test_unknown_char_position_after_tokens_and_spaces(self):
        with self.assertRaises(ValueError) as cm: tokenize("ab  (1) # 2")
        self.assertEqual(str(cm.exception), "unexpected character '#' at position 8")
    def test_unknown_char_at_start(self):
        with self.assertRaises(ValueError) as cm: tokenize("@")
        self.assertEqual(str(cm.exception), "unexpected character '@' at position 0")
    def test_lone_dot_is_error(self):
        with self.assertRaises(ValueError) as cm: tokenize("1 + .")
        self.assertEqual(str(cm.exception), "unexpected character '.' at position 4")
