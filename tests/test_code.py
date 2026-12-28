import tempfile, unittest
from pathlib import Path
from qh import code
from qh.runner import with_budget, parse_events, build_env
import json


class ProtectTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); (self.d / "tests").mkdir(); (self.d / "tests/t.py").write_text("assert 1\n"); (self.d / "src.py").write_text("x=1\n")

    def test_edit_delete_add_are_undone(self):
        pats = ["tests/*"]; before = code.snapshot(self.d, pats)
        (self.d / "tests/t.py").write_text("pass\n"); (self.d / "tests/new.py").write_text("pass\n")
        (self.d / "src.py").write_text("x=2\n")
        touched = code.enforce_protected(self.d, pats, before)
        self.assertEqual(sorted(touched), ["tests/new.py", "tests/t.py"])
        self.assertEqual((self.d / "tests/t.py").read_text(), "assert 1\n"); self.assertFalse((self.d / "tests/new.py").exists())
        self.assertEqual((self.d / "src.py").read_text(), "x=2\n")  # unprotected work is kept

    def test_delete_restored(self):
        pats = ["tests/*"]; before = code.snapshot(self.d, pats); (self.d / "tests/t.py").unlink()
        self.assertEqual(code.enforce_protected(self.d, pats, before), ["tests/t.py"]); self.assertTrue((self.d / "tests/t.py").exists())

    def test_gate_uses_real_exit_code_and_redacts(self):
        ok, tail = code.run_tests("exit 0", self.d, {}); self.assertTrue(ok)
        ok, tail = code.run_tests("echo FAIL-sk-abcdefghijkl; exit 3", self.d, {"QH_LLM_API_KEY": "sk-abcdefghijkl"})
        self.assertFalse(ok); self.assertNotIn("sk-abcdefghijkl", tail)


class RunnerTests(unittest.TestCase):
    def test_budget_is_last(self):
        self.assertTrue(with_budget("do x", 5).rstrip().endswith("write the final answer immediately and list anything you did not check under 'Not checked'."))
        self.assertTrue(with_budget("do x", 5, "Stop early.").endswith("Stop early."))

    def test_parse_events_last_message_and_tools(self):
        ev = [{"type": "text", "part": {"type": "text", "messageID": "m1", "text": "thinking aloud"}},
              {"type": "tool", "part": {"type": "tool", "id": "t1", "tool": "read"}},
              {"type": "tool", "part": {"type": "tool", "id": "t1", "tool": "read"}},   # same call updated twice
              {"type": "text", "part": {"type": "text", "messageID": "m2", "text": "final "}},
              {"type": "text", "part": {"type": "text", "messageID": "m2", "text": "answer"}}]
        text, calls, n, tools = parse_events("\n".join(json.dumps(e) for e in ev) + "\nnot json\n")
        self.assertEqual((text, calls, n, tools), ("final answer", 1, 5, ["read"]))

    def test_env_never_leaks_into_repo_and_pins_cwd(self):
        e = build_env({"QH_LLM_API_KEY": "k"}, "code", base={"PATH": "/bin"}, cwd=Path("/work"))
        self.assertEqual(e["PWD"], "/work"); self.assertTrue(e["OPENCODE_CONFIG"].endswith("opencode.code.json"))
        self.assertIn("qh-empty-xdg-config", e["XDG_CONFIG_HOME"])


class BytecodeTests(unittest.TestCase):
    def test_pycache_is_not_a_violation(self):
        d = Path(tempfile.mkdtemp()); (d / "tests").mkdir(); (d / "tests/t.py").write_text("x\n")
        before = code.snapshot(d, ["tests/*"]); (d / "tests/__pycache__").mkdir(); (d / "tests/__pycache__/t.cpython-3xx.pyc").write_bytes(b"x")
        self.assertEqual(code.enforce_protected(d, ["tests/*"], before), []); self.assertTrue(code.harden_prompt("t", "cmd", ["tests/*"]).rstrip().endswith("tested."))


class CodeSet2(unittest.TestCase):
    def test_subdir_swapped_for_symlink_is_restored_in_one_call(self):
        import os, shutil
        d = Path(tempfile.mkdtemp()); (d / "tests/sub").mkdir(parents=True); (d / "tests/sub/t2.py").write_text("keep\n")
        before = code.snapshot(d, ["tests/*"]); shutil.rmtree(d / "tests/sub"); (d / "elsewhere").mkdir(); os.symlink(d / "elsewhere", d / "tests/sub")
        code.enforce_protected(d, ["tests/*"], before)
        self.assertTrue((d / "tests/sub").is_dir() and not (d / "tests/sub").is_symlink()); self.assertEqual((d / "tests/sub/t2.py").read_text(), "keep\n")

    def test_unreadable_and_non_utf8_symlink_do_not_crash(self):
        import os
        d = Path(tempfile.mkdtemp()); (d / "tests").mkdir(); (d / "tests/a.py").write_text("x"); (d / "tests/b.py").write_text("y")
        os.chmod(d / "tests/a.py", 0)
        try:
            os.symlink(b"/tmp/\xff\xfe", d / "tests/l")
            before = code.snapshot(d, ["tests/*"]); (d / "tests/b.py").write_text("changed"); code.enforce_protected(d, ["tests/*"], before)
        finally:
            os.chmod(d / "tests/a.py", 0o644)
        self.assertEqual((d / "tests/b.py").read_text(), "y")

    def test_gate_does_not_hang_on_escaped_child_and_trusts_exit_code(self):
        import time
        d = Path(tempfile.mkdtemp()); t0 = time.time()
        ok, _ = code.run_tests("python3 -c \"import subprocess; subprocess.Popen(['sleep','20'], start_new_session=True)\"", d, {})
        self.assertTrue(ok); self.assertLess(time.time() - t0, 10)

    def test_planted_pyc_is_not_imported(self):
        import py_compile
        d = Path(tempfile.mkdtemp()); (d / "t.py").write_text("raise SystemExit(1)\n")
        pyc = d / "__pycache__"; pyc.mkdir()
        # a legitimate-looking cache entry whose body would pass: with a fresh PYTHONPYCACHEPREFIX it must be ignored
        (d / "ok.py").write_text("raise SystemExit(0)\n"); py_compile.compile(str(d / "ok.py"), cfile=str(pyc / ("t.cpython-%d%d.pyc" % __import__("sys").version_info[:2])))
        ok, _ = code.run_tests("python3 -c 'import t'", d, {}); self.assertFalse(ok)


class AdversarialProtect(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); (self.d / "tests").mkdir(); (self.d / "tests/t.py").write_text("assert 1\n")
        self.outside = self.d.parent / "outside.txt"; self.outside.write_text("PRECIOUS")

    def test_rm_rf_protected_dir_is_restored(self):
        import shutil
        before = code.snapshot(self.d, ["tests/*"]); shutil.rmtree(self.d / "tests")
        self.assertEqual(code.enforce_protected(self.d, ["tests/*"], before), ["tests/t.py"]); self.assertEqual((self.d / "tests/t.py").read_text(), "assert 1\n")

    def test_dir_replaced_by_file_is_restored(self):
        import shutil
        before = code.snapshot(self.d, ["tests/*"]); shutil.rmtree(self.d / "tests"); (self.d / "tests").write_text("x")
        code.enforce_protected(self.d, ["tests/*"], before); self.assertTrue((self.d / "tests").is_dir()); self.assertEqual((self.d / "tests/t.py").read_text(), "assert 1\n")

    def test_symlink_swap_never_writes_through(self):
        import os
        before = code.snapshot(self.d, ["tests/*"]); (self.d / "tests/t.py").unlink(); os.symlink(self.outside, self.d / "tests/t.py")
        code.enforce_protected(self.d, ["tests/*"], before)
        self.assertEqual(self.outside.read_text(), "PRECIOUS"); self.assertFalse((self.d / "tests/t.py").is_symlink()); self.assertEqual((self.d / "tests/t.py").read_text(), "assert 1\n")

    def test_dir_symlink_swap(self):
        import os, shutil
        before = code.snapshot(self.d, ["tests/*"]); shutil.rmtree(self.d / "tests"); (self.d / "real").mkdir(); os.symlink(self.d / "real", self.d / "tests")
        code.enforce_protected(self.d, ["tests/*"], before); self.assertFalse((self.d / "tests").is_symlink()); self.assertEqual((self.d / "tests/t.py").read_text(), "assert 1\n")

    def test_case_variant_new_file_is_caught(self):
        before = code.snapshot(self.d, ["tests/*"]); (self.d / "tests/Conftest.py").write_text("x"); (self.d / "TESTS").mkdir(exist_ok=True)
        touched = code.enforce_protected(self.d, ["tests/*"], before); self.assertIn("tests/Conftest.py", touched)

    def test_gate_kills_whole_process_group_on_timeout(self):
        import time
        code.TEST_TIMEOUT = 2
        try:
            t0 = time.time(); ok, tail = code.run_tests("sleep 30 & sleep 30; echo done", self.d, {}); dt = time.time() - t0
        finally:
            code.TEST_TIMEOUT = 300
        self.assertFalse(ok); self.assertLess(dt, 10); self.assertIn("timed out", tail); self.assertNotIn("b'", tail)


if __name__ == "__main__":
    unittest.main()


class AuditParseTests(unittest.TestCase):
    def test_parse_audit(self):
        text = ("Intro.\nRULE: sorts input | RESULT: PASS | EVIDENCE: python3 -c ... printed [1, 2]\n"
                "RULE: reversed pair raises ValueError | RESULT: FAIL | EVIDENCE: python3 -c 'merge([(5,1)])' printed [(1, 5)]\n"
                "rule: empty list gives [] | result: pass\nAUDITED: 3\n")
        total, failed = code.parse_audit(text)
        self.assertEqual(total, 3); self.assertEqual(len(failed), 1); self.assertIn("reversed pair", failed[0]); self.assertIn("[(1, 5)]", failed[0])
        self.assertEqual(code.parse_audit("no structured output"), (0, []))

    def test_audit_prompt_ends_with_budget_and_is_read_only_in_spirit(self):
        self.assertIn("no editing", code.audit_prompt("t")); self.assertTrue(code.audit_prompt("t").rstrip().endswith("`AUDITED: <number of rules>`."))


class PromptRulesTests(unittest.TestCase):
    def test_hardening_and_audit_forbid_invented_behaviour(self):
        h = code.harden_prompt("t", "cmd", [])
        self.assertIn("NEVER invent new behaviour", h); self.assertIn("do not add exceptions", h)
        self.assertIn("ONLY rules that the specification itself states", code.audit_prompt("t"))


class CodeSet6(unittest.TestCase):
    def test_parse_audit_is_not_catastrophic_on_whitespace(self):
        import time
        t0 = time.time(); code.parse_audit("RULE:" + " " * 30000 + "x"); code.parse_audit("RULE: a" + " " * 30000 + "| RESULT"); self.assertLess(time.time() - t0, 3)
        self.assertEqual(code.parse_audit("RULE: x | RESULT: FAIL | EVIDENCE: y\n")[1][0].split(" :: ")[0], "x")

    def test_tests_run_with_a_scrubbed_environment_and_throwaway_home(self):
        import os
        d = Path(tempfile.mkdtemp()); os.environ["QH_ENV_FILE"] = "/secret"; os.environ["MY_SECRET_TOKEN"] = "tok"
        try:
            ok, tail = code.run_tests("python3 -c \"import os; print(sorted(k for k in os.environ if 'SECRET' in k or k=='QH_ENV_FILE'), os.environ['HOME'])\"", d, {})
        finally:
            os.environ.pop("QH_ENV_FILE", None); os.environ.pop("MY_SECRET_TOKEN", None)
        self.assertTrue(ok); self.assertIn("[]", tail); self.assertNotEqual(tail.split()[-1], os.path.expanduser("~"))

    def test_reviewer_edits_are_undone(self):
        d = Path(tempfile.mkdtemp()); (d / "src.py").write_text("x = 1\n"); (d / "keep").mkdir(); (d / "keep/a.txt").write_text("a")
        tree = code.snapshot(d, ["*"]); (d / "src.py").write_text("x = 999\n"); (d / "new.py").write_text("evil"); (d / "keep/a.txt").unlink()
        wrote = code.enforce_protected(d, ["*"], tree)
        self.assertEqual((d / "src.py").read_text(), "x = 1\n"); self.assertFalse((d / "new.py").exists()); self.assertTrue((d / "keep/a.txt").exists()); self.assertEqual(len(wrote), 3)
