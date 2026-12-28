import tempfile, unittest
from summary import summarise

def write(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False); f.write(text); f.close(); return f.name

class H(unittest.TestCase):
    def test_quoted_comma_column_is_text(self): self.assertEqual(summarise(write('n,t\n1,"a,b"\n2,"c"\n')), {"n": {"count": 2, "mean": 1.5, "min": 1.0, "max": 2.0}})
    def test_mixed_column_dropped(self): self.assertEqual(summarise(write("a,b\n1,2\nx,4\n")), {"b": {"count": 2, "mean": 3.0, "min": 2.0, "max": 4.0}})
    def test_all_blank_column_dropped(self): self.assertEqual(summarise(write("a,b\n1,\n2,\n")), {"a": {"count": 2, "mean": 1.5, "min": 1.0, "max": 2.0}})
    def test_negative_and_float(self): self.assertEqual(summarise(write("v\n-1.5\n2.5\n"))["v"], {"count": 2, "mean": 0.5, "min": -1.5, "max": 2.5})
    def test_header_only(self): self.assertEqual(summarise(write("a,b\n")), {})
