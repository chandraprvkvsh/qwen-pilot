import ast, unittest
import orders
from orders import process

def tree():
    with open(orders.__file__) as f: return ast.parse(f.read())

class H(unittest.TestCase):
    # structure
    def test_at_least_three_top_level_helpers(self):
        fns = [n for n in tree().body if isinstance(n, ast.FunctionDef)]
        self.assertIn("process", [f.name for f in fns])
        self.assertGreaterEqual(len([f for f in fns if f.name != "process"]), 3)
    def test_process_is_short_and_uses_helpers(self):
        fns = {n.name: n for n in tree().body if isinstance(n, ast.FunctionDef)}
        p = fns["process"]; first = p.body[1] if ast.get_docstring(p) is not None else p.body[0]  # docstring does not count
        self.assertLessEqual(p.end_lineno - first.lineno + 1, 30)
        called = {c.func.id for c in ast.walk(p) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
        self.assertGreaterEqual(len(called & (set(fns) - {"process"})), 3)
    def test_process_signature_and_return_keys(self):
        r = process([]); self.assertEqual(r, {"valid": [], "errors": [], "by_customer": {}, "total": 0.0})
    # behaviour on odd inputs
    def test_whitespace_and_case(self):
        r = process(["  9 , mary  jane , 3 , 2.5 , half  "])
        self.assertEqual(r["valid"], [("9", "Mary  Jane", 3.75)])
    def test_coupon_case_insensitive_and_empty_field(self):
        r = process(["1,a,1,10,save10", "2,b,1,10,"]); self.assertEqual([v[2] for v in r["valid"]], [9.0, 10.0])
    def test_unknown_coupon_message_keeps_case(self):
        self.assertEqual(process(["1,a,1,1,Vip5"])["errors"], ["line 1: unknown coupon Vip5"])
    def test_six_fields_and_three_fields(self):
        r = process(["1,a,1,1,HALF,x", "1,a,1"]); self.assertEqual(r["errors"], ["line 1: expected 4 or 5 fields", "line 2: expected 4 or 5 fields"])
    def test_qty_rules(self):
        r = process(["1,a,0,1", "2,a,-3,1", "3,a,2.0,1", "4,a, ,1"])
        self.assertEqual(r["errors"], ["line %d: bad qty" % i for i in (1, 2, 3, 4)])
    def test_price_rules(self):
        r = process(["1,a,1,-1", "2,a,1,abc", "3,a,1,0"])
        self.assertEqual(r["errors"], ["line 1: bad price", "line 2: bad price"]); self.assertEqual(r["valid"], [("3", "A", 0.0)])
    def test_only_first_error_reported(self):
        self.assertEqual(process(["1,a,x,y,ZZZ"])["errors"], ["line 1: bad qty"])
    def test_error_order_price_before_coupon_before_duplicate(self):
        r = process(["1,a,1,1", "1,a,1,bad,ZZZ", "1,a,1,1,ZZZ", "1,a,1,1,HALF"])
        self.assertEqual(r["errors"], ["line 2: bad price", "line 3: unknown coupon ZZZ", "line 4: duplicate id 1"])
    def test_invalid_line_id_not_remembered(self):
        r = process(["5,a,x,1", "5,a,1,1"]); self.assertEqual(r["errors"], ["line 1: bad qty"]); self.assertEqual(len(r["valid"]), 1)
    def test_line_numbers_count_comments_and_blanks(self):
        r = process(["# c", "", "  ", "1,a,x,1"]); self.assertEqual(r["errors"], ["line 4: bad qty"])
    def test_hash_after_strip(self):
        self.assertEqual(process(["   # indented"]), {"valid": [], "errors": [], "by_customer": {}, "total": 0.0})
    def test_rounding_per_line_then_sum(self):
        r = process(["1,a,3,0.335", "2,a,1,0.005"])
        self.assertEqual([v[2] for v in r["valid"]], [round(3 * 0.335, 2), round(0.005, 2)])
        self.assertEqual(r["total"], round(sum(v[2] for v in r["valid"]), 2))
    def test_by_customer_order_and_merge(self):
        r = process(["1,zed,1,1", "2,amy,1,2", "3,ZED,2,1.5"])
        self.assertEqual(list(r["by_customer"].items()), [("Zed", 4.0), ("Amy", 2.0)])
    def test_title_case_quirk(self):
        self.assertEqual(process(["1,o'neil mc-gee,1,1"])["valid"][0][1], "O'Neil Mc-Gee")
    def test_accepts_generator(self):
        self.assertEqual(process(iter(["1,a,1,1"]))["total"], 1.0)
    def test_float_noise_total(self):
        r = process(["1,a,1,0.1", "2,a,1,0.2", "3,a,1,0.3"]); self.assertEqual(r["total"], 0.6)
