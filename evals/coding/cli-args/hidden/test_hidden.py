import ast, contextlib, io, unittest
import cli
from cli import parse_args

def run_err(argv):
    err, out = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
        with unittest.TestCase().assertRaises(SystemExit) as cm: parse_args(argv)
    return cm.exception.code, err.getvalue(), out.getvalue()

class H(unittest.TestCase):
    def test_no_forbidden_imports(self):
        with open(cli.__file__) as f: tree = ast.parse(f.read())
        names = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import): names |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module: names.add(n.module.split(".")[0])
        self.assertFalse(names & {"argparse", "optparse", "getopt", "click", "typer"}, names)
    def test_clustered_short_flags(self): self.assertEqual(parse_args(["-vvv"])["verbose"], 3)
    def test_cluster_mixed_with_separate(self): self.assertEqual(parse_args(["-vv", "-v", "--verbose"])["verbose"], 4)
    def test_out_value_may_start_with_dash(self): self.assertEqual(parse_args(["--out", "-weird"])["out"], "-weird")
    def test_out_value_is_not_a_file(self): self.assertEqual(parse_args(["--out", "o", "f"]), {"verbose": 0, "out": "o", "files": ["f"]})
    def test_out_equals_keeps_later_equals(self): self.assertEqual(parse_args(["--out=a=b"])["out"], "a=b")
    def test_last_out_wins(self): self.assertEqual(parse_args(["--out=a", "--out", "b"])["out"], "b")
    def test_dash_alone_is_positional(self): self.assertEqual(parse_args(["-", "f"])["files"], ["-", "f"])
    def test_options_and_files_mixed_in_order(self):
        r = parse_args(["a", "-v", "b", "--out=o", "c"]); self.assertEqual(r, {"verbose": 1, "out": "o", "files": ["a", "b", "c"]})
    def test_double_dash_makes_everything_after_positional(self):
        r = parse_args(["-v", "--", "--out", "-v", "--", "x"])
        self.assertEqual(r, {"verbose": 1, "out": None, "files": ["--out", "-v", "--", "x"]})
    def test_out_value_after_double_dash_token_is_taken_literally(self):
        self.assertEqual(parse_args(["--out", "--"])["out"], "--")
    def test_unknown_long_option(self):
        code, err, out = run_err(["--bogus"]); self.assertEqual(code, 2); self.assertIn("--bogus", err); self.assertEqual(out, "")
    def test_unknown_short_option(self):
        code, err, out = run_err(["a", "-x"]); self.assertEqual(code, 2); self.assertIn("-x", err); self.assertEqual(out, "")
    def test_unknown_in_cluster(self):
        code, err, _ = run_err(["-vx"]); self.assertEqual(code, 2); self.assertTrue(err.strip())
    def test_verbose_with_value_is_unknown(self):
        code, err, _ = run_err(["--verbose=1"]); self.assertEqual(code, 2); self.assertIn("--verbose=1", err)
    def test_out_missing_value(self):
        code, err, _ = run_err(["--out"]); self.assertEqual(code, 2); self.assertIn("--out", err)
    def test_out_empty_value(self):
        code, err, _ = run_err(["--out="]); self.assertEqual(code, 2); self.assertIn("--out", err)
    def test_unknown_after_double_dash_is_fine(self): self.assertEqual(parse_args(["--", "--bogus"])["files"], ["--bogus"])
    def test_error_message_single_line(self):
        _, err, _ = run_err(["--nope"]); self.assertEqual(len(err.strip().splitlines()), 1)
    def test_does_not_modify_argv(self):
        a = ["-v", "x"]; parse_args(a); self.assertEqual(a, ["-v", "x"])
