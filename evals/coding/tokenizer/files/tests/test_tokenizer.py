import unittest
from tokenizer import tokenize

class T(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(tokenize("1 + 2"), [("NUM", "1"), ("OP", "+"), ("NUM", "2")])
    def test_parens_and_ids(self):
        self.assertEqual(tokenize("(x*3)"), [("LPAREN", "("), ("ID", "x"), ("OP", "*"), ("NUM", "3"), ("RPAREN", ")")])
    def test_unary_minus_is_separate(self):
        self.assertEqual(tokenize("-4"), [("OP", "-"), ("NUM", "4")])
    def test_unknown_char_raises(self):
        with self.assertRaises(ValueError): tokenize("1 $ 2")
