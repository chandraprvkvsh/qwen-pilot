import json, os, re, subprocess, tempfile, unittest
from pathlib import Path
from qh import config_gen, install

REPO = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    def test_committed_configs_match_generator(self):
        for kind in ("code", "research", "default"):
            self.assertEqual(json.loads((REPO / "opencode" / f"opencode.{kind}.json").read_text()), config_gen.build(kind), kind)

    def test_no_literal_credentials_or_hosts(self):
        for kind in ("code", "research", "default"):
            text = json.dumps(config_gen.build(kind))
            self.assertIn("{env:QH_LLM_API_KEY}", text); self.assertIn("{env:QH_LLM_BASE_URL}", text)
            self.assertIsNone(re.search(r"sk-[A-Za-z0-9]{10,}|Bearer\s+\w{10,}|\b\d{1,3}(\.\d{1,3}){3}\b", text))

    def test_web_tools_only_for_researcher(self):
        for kind in ("research", "default"):
            c = config_gen.build(kind)
            top = {(p["action"], p["effect"]) for p in c["permissions"] if p["resource"] == "*"}
            self.assertIn(("webfetch", "deny"), top); self.assertIn(("searxng_*", "deny"), top)
            allow = {p["action"] for p in c["agents"]["researcher"]["permissions"] if p["effect"] == "allow"}
            self.assertTrue({"webfetch", "searxng_*"} <= allow)
            self.assertIn(("edit", "deny"), {(p["action"], p["effect"]) for p in c["agents"]["researcher"]["permissions"]})
            self.assertIn(("shell", "deny"), {(p["action"], p["effect"]) for p in c["agents"]["researcher"]["permissions"]})
        self.assertNotIn("mcp", config_gen.build("code"))
        coder = config_gen.build("default")["agents"]["coder"]["permissions"]
        self.assertFalse(any(p["action"] in ("webfetch", "searxng_*", "execute", "context7_*") and p["effect"] == "allow" for p in coder))
        self.assertIn(("execute", "deny"), {(p["action"], p["effect"]) for p in coder})   # Code Mode has fetch(): no second route to the web

    def test_key_file_denied_to_shell(self):
        denies = {p["resource"] for p in config_gen.build("code")["permissions"] if p["action"] == "shell" and p["effect"] == "deny"}
        for needed in ("*qwen-pilot*", "*QH_LLM_API_KEY*", "*~/.config*", "printenv*", "env"):
            self.assertIn(needed, denies)

    def test_instructions_exist(self):
        self.assertTrue((REPO / "opencode/instructions/qwen-rules.md").is_file())
        for a in ("coder", "researcher", "writer", "reviewer", "judge"):
            self.assertTrue((REPO / "opencode/agents" / f"{a}.md").is_file(), a)


class JsoncTests(unittest.TestCase):
    def test_comments_urls_and_trailing_commas(self):
        text = '{\n // c\n "a": "http://x.example/v1", /* b */ "b": ["*://*", "//not a comment",], "c": 1,\n}'
        self.assertEqual(json.loads(install.strip_jsonc(text)), {"a": "http://x.example/v1", "b": ["*://*", "//not a comment"], "c": 1})

    def test_escaped_quote_in_string(self):
        self.assertEqual(json.loads(install.strip_jsonc('{"a": "say \\"hi\\" // still string"}')), {"a": 'say "hi" // still string'})


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()) / "opencode"; self.d.mkdir()
        (self.d / "opencode.json").write_text('{\n // mine\n "agents": {"architect": {"model": "x"}, "reviewer": {"steps": 1}},\n "commands": {"deep": {"template": "t"}},\n'
                                              ' "experimental": {"todo": true}, "compaction": {"background": true}, "custom": 5,\n}')
        (self.d / "qwen-pilot.md").write_text("old rules")

    def test_merge_preserves_user_keys_and_overrides_managed(self):
        install.install(self.d)
        out = install.load_jsonc(self.d / "opencode.json")
        self.assertEqual(out["custom"], 5); self.assertEqual(out["commands"], {"deep": {"template": "t"}})
        self.assertEqual(out["agents"]["architect"], {"model": "x"}); self.assertEqual(out["agents"]["reviewer"]["steps"], 25)
        self.assertTrue(out["compaction"]["background"]); self.assertEqual(out["default_agent"], "coder")
        self.assertTrue(list(self.d.glob("opencode.json.backup-*"))); self.assertTrue(list(self.d.glob("qwen-pilot.md.backup-*")))
        self.assertTrue((self.d / "qwen-pilot.md").is_symlink())

    def test_idempotent_and_dry_run_writes_nothing(self):
        before = (self.d / "opencode.json").read_text(); install.install(self.d, dry_run=True)
        self.assertEqual((self.d / "opencode.json").read_text(), before); self.assertFalse(list(self.d.glob("*backup*")))
        install.install(self.d); first = (self.d / "opencode.json").read_text(); install.install(self.d)
        self.assertEqual((self.d / "opencode.json").read_text(), first)

    def test_fresh_install_has_instructions_and_keeps_user_mcp(self):
        d = Path(tempfile.mkdtemp()) / "oc"; install.install(d)
        self.assertTrue(install.load_jsonc(d / "opencode.json")["instructions"][0].endswith("qwen-pilot.md"))
        (d / "opencode.json").write_text(json.dumps({"mcp": {"servers": {"mine": {"type": "local", "command": ["x"]}}}}))
        install.install(d); out = install.load_jsonc(d / "opencode.json")
        self.assertIn("mine", out["mcp"]["servers"]); self.assertIn("searxng", out["mcp"]["servers"])

    def test_second_run_does_not_overwrite_first_backup_and_symlinked_config_is_written_through(self):
        install.install(self.d); install.install(self.d)
        self.assertGreaterEqual(len(list(self.d.glob("opencode.json.backup-*"))), 2)
        first = sorted(self.d.glob("opencode.json.backup-*"))[0]; self.assertIn("// mine", first.read_text())
        real = Path(tempfile.mkdtemp()) / "dot.json"; real.write_text("{}"); d2 = Path(tempfile.mkdtemp()) / "oc"; d2.mkdir(); (d2 / "opencode.json").symlink_to(real)
        install.install(d2); self.assertTrue((d2 / "opencode.json").is_symlink()); self.assertIn("providers", json.loads(real.read_text()))

    def test_dry_run_creates_nothing(self):
        d = Path(tempfile.mkdtemp()) / "never"; install.install(d, dry_run=True); self.assertFalse(d.exists())

    def test_researcher_has_no_file_access_and_key_dump_patterns_denied(self):
        perms = {(p["action"], p["effect"]) for p in config_gen.build("default")["agents"]["researcher"]["permissions"]}
        for a in ("read", "grep", "glob", "list", "edit", "shell"): self.assertIn((a, "deny"), perms)
        deny = {p["resource"] for p in config_gen.build("code")["permissions"] if p["action"] == "shell" and p["effect"] == "deny"}
        for need in ("export*", "declare*", "*os.environ*", "/usr/bin/env"[0:0] + "*/env", "env *"): self.assertIn(need, deny)

    def test_existing_reviewer_md_not_clobbered(self):
        (self.d / "agents").mkdir(); (self.d / "agents/reviewer.md").write_text("mine")
        install.install(self.d); self.assertEqual((self.d / "agents/reviewer.md").read_text(), "mine")


class InstallSet2(unittest.TestCase):
    def test_comment_between_comma_and_bracket_and_null_sections(self):
        self.assertEqual(json.loads(install.strip_jsonc('{"a":1, // c\n}')), {"a": 1})
        d = Path(tempfile.mkdtemp()) / "oc"; d.mkdir(); (d / "opencode.json").write_text('{"mcp": null, "agents": null, "compaction": null}')
        install.install(d); out = install.load_jsonc(d / "opencode.json"); self.assertIn("searxng", out["mcp"]["servers"])

    def test_agent_env_is_an_allow_list(self):
        from qh.runner import build_env
        base = {"PATH": "/bin", "HOME": "/h", "QH_ENV_FILE": "/secret/file", "AWS_SECRET_ACCESS_KEY": "x", "GITHUB_TOKEN": "y", "OPENCODE_X": "1", "LC_ALL": "C"}
        e = build_env({"QH_LLM_API_KEY": "tok"}, "code", base=base, cwd=Path("/w"))
        for bad in ("QH_ENV_FILE", "AWS_SECRET_ACCESS_KEY", "GITHUB_TOKEN"): self.assertNotIn(bad, e)
        for good in ("PATH", "HOME", "LC_ALL"): self.assertIn(good, e)


import shutil


@unittest.skipUnless(shutil.which("git"), "git not installed")
class RepoHygieneTests(unittest.TestCase):
    def test_tracked_files_have_no_personal_data(self):
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=REPO, capture_output=True, text=True).stdout.split()
        pat = re.compile(r"/Users/[A-Za-z0-9._-]+|/home/[a-z][\w.-]+|\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+|sk-[A-Za-z0-9]{16,}|@(?:gmail|outlook|hotmail)\.", re.I)
        allowed = re.compile(r"10\.0\.0\.10|/Users/(x|me|you|alice|bob|user|name)\b")
        hits = []
        for f in files:
            p = REPO / f
            if p.is_file() and p.suffix not in (".png", ".jpg", ".pyc"):
                for n, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
                    if f not in ("tests/test_config_install.py", "tests/test_env.py", "src/qh/env.py") and pat.search(line) and not allowed.search(line):
                        hits.append(f"{f}:{n}")
        self.assertEqual(hits, [])

    def test_env_files_ignored(self):
        r = subprocess.run(["git", "check-ignore", ".env.local", ".env", ".qh/x"], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(len(r.stdout.split()), 3)


if __name__ == "__main__":
    unittest.main()


class SubagentDenyTests(unittest.TestCase):
    def test_no_harness_agent_can_delegate(self):
        for kind in ("code", "research", "default"):
            c = config_gen.build(kind)
            self.assertIn(("subagent", "deny"), {(p["action"], p["effect"]) for p in c["permissions"]}, kind)
            for name, agent in c["agents"].items():
                eff = {(p["action"], p["effect"]) for p in agent.get("permissions", [])}
                self.assertTrue(("subagent", "deny") in eff or ("*", "deny") in eff, f"{kind}/{name} may delegate")
