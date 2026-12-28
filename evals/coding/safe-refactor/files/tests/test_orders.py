import ast, os, unittest
import orders
from orders import process

class T(unittest.TestCase):
    def test_valid_and_total(self):
        r = process(["1,ann lee,2,10.00", "2,bob ray,1,5.50,SAVE10"])
        self.assertEqual(r["valid"], [("1", "Ann Lee", 20.0), ("2", "Bob Ray", 4.95)])
        self.assertEqual(r["total"], 24.95)
        self.assertEqual(r["by_customer"], {"Ann Lee": 20.0, "Bob Ray": 4.95})
    def test_errors_numbered_over_all_lines(self):
        r = process(["1,a,1,1.0", "", "2,b,x,1.0", "3,c,1"])
        self.assertEqual(r["errors"], ["line 3: bad qty", "line 4: expected 4 or 5 fields"])
    def test_comments_and_blanks_skipped(self):
        self.assertEqual(process(["# note", "  ", "7,z,1,2.0"])["total"], 2.0)
    def test_duplicate_id(self):
        r = process(["1,a,1,1.0", "1,b,1,1.0"])
        self.assertEqual(r["errors"], ["line 2: duplicate id 1"]); self.assertEqual(len(r["valid"]), 1)
    def test_split_into_helpers(self):
        with open(orders.__file__) as f: tree = ast.parse(f.read())
        helpers = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name != "process"]
        self.assertGreaterEqual(len(helpers), 3)
