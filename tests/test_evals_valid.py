"""The eval tasks themselves must be sound, or live results mean nothing: starter fails, reference passes visible AND hidden."""
import json, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = sorted(p for p in (ROOT / "evals/coding").iterdir() if (p / "task.md").exists())


def run(cmd, cwd):
    return subprocess.run([sys.executable, *cmd], cwd=cwd, capture_output=True, text=True, timeout=120).returncode


class CodingTaskTests(unittest.TestCase):
    def test_every_task_is_sound(self):
        self.assertGreaterEqual(len(TASKS), 9)
        for t in TASKS:
            with self.subTest(task=t.name):
                self.assertTrue((t / "reference").is_dir(), "missing reference solution")
                a = Path(tempfile.mkdtemp()); shutil.copytree(t / "files", a, dirs_exist_ok=True)
                self.assertNotEqual(run(["-m", "unittest", "discover", "-s", "tests", "-q"], a), 0, "starter must fail its visible tests")
                b = Path(tempfile.mkdtemp()); shutil.copytree(t / "files", b, dirs_exist_ok=True); shutil.copytree(t / "reference", b, dirs_exist_ok=True)
                shutil.copy(t / "hidden/test_hidden.py", b)
                self.assertEqual(run(["-m", "unittest", "discover", "-s", "tests", "-q"], b), 0, "reference must pass visible tests")
                self.assertEqual(run(["-m", "unittest", "test_hidden", "-q"], b), 0, "reference must pass hidden tests")


class LocalResearchScenarioTests(unittest.TestCase):
    def test_scenarios_are_well_formed_and_facts_are_on_the_pages(self):
        f = ROOT / "evals/research/local.json"
        if not f.exists():
            self.skipTest("no local scenarios")
        specs = json.loads(f.read_text())
        self.assertGreaterEqual(len(specs), 10)
        for s in specs:
            with self.subTest(s["id"]):
                self.assertTrue({"id", "question", "pages", "expect_all"} <= set(s))
                pages = " ".join(s["pages"].values()).lower()
                if s.get("expects_absence"):
                    continue                                   # the no-answer scenario expects an absence
                for alts in s["expect_all"]:
                    self.assertTrue(any(a.lower() in pages for a in alts), f"none of {alts} appears on a page")
                for u in re.findall(r"\{BASE\}(/[\w./-]*)", s["question"]):
                    self.assertIn(u, s["pages"], f"{u} is named in the question but not served")


if __name__ == "__main__":
    unittest.main()
