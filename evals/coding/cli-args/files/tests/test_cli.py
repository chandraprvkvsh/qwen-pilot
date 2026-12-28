import unittest
from cli import parse_args

class T(unittest.TestCase):
    def test_defaults(self): self.assertEqual(parse_args([]), {"verbose": 0, "out": None, "files": []})
    def test_flags_and_files(self):
        self.assertEqual(parse_args(["-v", "a.txt", "--verbose", "b.txt"]), {"verbose": 2, "out": None, "files": ["a.txt", "b.txt"]})
    def test_out_forms(self):
        self.assertEqual(parse_args(["--out", "x"])["out"], "x"); self.assertEqual(parse_args(["--out=y"])["out"], "y")
    def test_double_dash(self): self.assertEqual(parse_args(["--", "-v"]), {"verbose": 0, "out": None, "files": ["-v"]})
    def test_unknown_exits_2(self):
        with self.assertRaises(SystemExit) as cm: parse_args(["--bogus"])
        self.assertEqual(cm.exception.code, 2)
