import os, tempfile, unittest
from summary import summarise

def write(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False); f.write(text); f.close(); return f.name

class T(unittest.TestCase):
    def test_basic(self):
        r = summarise(write("a,b\n1,x\n3,y\n"))
        self.assertEqual(r, {"a": {"count": 2, "mean": 2.0, "min": 1.0, "max": 3.0}})
    def test_blank_cells_skipped(self):
        r = summarise(write("a\n1\n\n5\n"))
        self.assertEqual(r["a"]["count"], 2)
