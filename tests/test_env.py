import os, tempfile, unittest
from pathlib import Path
from unittest import mock
from qh import env


class EnvTests(unittest.TestCase):
    def write(self, text):
        d = Path(tempfile.mkdtemp()); f = d / "e.env"; f.write_text(text); return d, f

    def test_url_rules(self):
        for ok in ("https://h.example/v1", "http://127.0.0.1:8081/v1", "http://10.0.0.10:8081/v1", "http://localhost:1/v1/"):
            env.validate_base_url(ok)
        for bad in ("http://example.com/v1", "http://10.0.0.10.evil.example/v1", "http://0x0A00000A/v1", "http://167772170/v1",
                    "https://u:p@h.example/v1", "https://h.example/v1?x=1", "https://h.example/api", "ftp://h.example/v1", "http://[::ffff:10.0.0.10]/v1"):
            with self.assertRaises(env.EnvError, msg=bad):
                env.validate_base_url(bad)

    def test_file_precedence_and_no_mixing(self):
        d, f = self.write("QH_LLM_BASE_URL=https://a.example/v1\nQH_LLM_API_KEY=k-file-1234567890\nUNKNOWN=1\n")
        with mock.patch.dict(os.environ, {"QH_ENV_FILE": str(f), "QH_LLM_BASE_URL": "https://env.example/v1"}, clear=True):
            s, src = env.load_settings(d)
        self.assertEqual(src, "QH_ENV_FILE")           # env had only the URL, so it is skipped, never mixed with the file's key
        self.assertEqual(s["QH_LLM_BASE_URL"], "https://a.example/v1")
        self.assertNotIn("UNKNOWN", s)

    def test_placeholders_refused_and_error_has_no_secret(self):
        d, f = self.write("QH_LLM_BASE_URL=https://your-model-host.example/v1\nQH_LLM_API_KEY=paste-your-api-key-here\n")
        with mock.patch.dict(os.environ, {"QH_ENV_FILE": str(f)}, clear=True):
            with self.assertRaises(env.EnvError):
                env.load_settings(d)
        d, f = self.write("QH_LLM_BASE_URL=http://example.com/v1\nQH_LLM_API_KEY=SECRETSECRET123\n")
        with mock.patch.dict(os.environ, {"QH_ENV_FILE": str(f)}, clear=True):
            with self.assertRaises(env.EnvError) as cm:
                env.load_settings(d)
        self.assertNotIn("SECRETSECRET123", str(cm.exception))

    def test_redact(self):
        s = {"QH_LLM_API_KEY": "sk-abcdefghijklmnop"}
        out = env.redact("key sk-abcdefghijklmnop and prefix sk-abcdefg tail", s)
        self.assertNotIn("sk-abcdefghij", out)

    def test_hash_inside_unquoted_value_is_data(self):
        d, f = self.write("QH_LLM_BASE_URL=https://a.example/v1\nQH_LLM_API_KEY=abc#def12345678 # trailing comment\n")
        self.assertEqual(env.parse_env_file(f)["QH_LLM_API_KEY"], "abc#def12345678")

    def test_backslash_in_unquoted_key_is_data_and_bad_port_refused(self):
        d, f = self.write("QH_LLM_BASE_URL=https://a.example/v1\nQH_LLM_API_KEY=ab\\cd1234567890\n")
        self.assertEqual(env.parse_env_file(f)["QH_LLM_API_KEY"], "ab\\cd1234567890")
        with self.assertRaises(env.EnvError): env.validate_base_url("http://127.0.0.1:99999/v1")

    def test_no_endpoint(self):
        with mock.patch.dict(os.environ, {"HOME": tempfile.mkdtemp()}, clear=True):
            with self.assertRaises(env.EnvError):
                env.load_settings(Path(tempfile.mkdtemp()))


class AliasTests(unittest.TestCase):
    URL, KEY = "https://a.example/v1", "k-alias-1234567890"

    def load(self, environ, file_text=None):
        d = Path(tempfile.mkdtemp())
        environ = dict(environ, HOME=str(d))
        if file_text is not None:
            f = d / "e.env"; f.write_text(file_text); environ["QH_ENV_FILE"] = str(f)
        with mock.patch.dict(os.environ, environ, clear=True):
            return env.load_settings(d)

    def test_llm_names_alias_when_local_unset(self):
        s, _ = self.load({"LLM_BASE_URL": self.URL + "/", "LLM_API_KEY": self.KEY, "LLM_MODEL": "m1"})
        self.assertEqual((s["QH_LLM_BASE_URL"], s["QH_LLM_API_KEY"], s["QH_LLM_MODEL"]), (self.URL, self.KEY, "m1"))

    def test_local_names_take_precedence(self):
        s, _ = self.load({"QH_LLM_BASE_URL": self.URL, "QH_LLM_API_KEY": self.KEY, "QH_LLM_MODEL": "loc",
                          "LLM_BASE_URL": "https://other.example/v1", "LLM_API_KEY": "other-key-123456", "LLM_MODEL": "alias"})
        self.assertEqual((s["QH_LLM_BASE_URL"], s["QH_LLM_API_KEY"], s["QH_LLM_MODEL"]), (self.URL, self.KEY, "loc"))

    def test_partial_mix_per_name(self):
        s, _ = self.load({"QH_LLM_BASE_URL": self.URL, "LLM_API_KEY": self.KEY})
        self.assertEqual(s["QH_LLM_API_KEY"], self.KEY)

    def test_aliases_in_env_file(self):
        s, src = self.load({}, f"LLM_BASE_URL={self.URL}\nLLM_API_KEY={self.KEY}\nLLM_MODEL=fm\n")
        self.assertEqual((src, s["QH_LLM_MODEL"], s["QH_LLM_BASE_URL"]), ("QH_ENV_FILE", "fm", self.URL))

    def test_alias_values_keep_strictness(self):
        with self.assertRaises(env.EnvError):
            self.load({"LLM_BASE_URL": "http://example.com/v1", "LLM_API_KEY": self.KEY})
        with self.assertRaises(env.EnvError):
            self.load({"LLM_BASE_URL": "https://your-model-host.example/v1", "LLM_API_KEY": self.KEY})
        with self.assertRaises(env.EnvError):
            self.load({"LLM_BASE_URL": self.URL, "LLM_API_KEY": "paste-your-api-key-here"})

    def test_agent_env_does_not_inherit_raw_alias_key(self):
        from qh import runner
        s, _ = self.load({"LLM_BASE_URL": self.URL, "LLM_API_KEY": self.KEY})
        child = runner.build_env({**s, "QH_LLM_API_KEY": "proxy-token"}, "code",
                                 base={"LLM_API_KEY": self.KEY, "LLM_BASE_URL": self.URL, "PATH": "/usr/bin"})
        self.assertNotIn("LLM_API_KEY", child)
        self.assertNotIn(self.KEY, repr(child))

    def test_redact_and_no_secret_in_error_for_alias_key(self):
        s, _ = self.load({"LLM_BASE_URL": self.URL, "LLM_API_KEY": self.KEY})
        self.assertNotIn(self.KEY, env.redact("x " + self.KEY, s))
        with self.assertRaises(env.EnvError) as cm:
            self.load({"LLM_BASE_URL": "http://example.com/v1", "LLM_API_KEY": self.KEY})
        self.assertNotIn(self.KEY, str(cm.exception))


class EndpointProbeTests(unittest.TestCase):
    def test_down_and_up_and_no_secret_in_detail(self):
        import http.server, threading
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.headers.get("Authorization") == "Bearer good-key-123456" else 401); self.end_headers(); self.wfile.write(b"{}")
            def log_message(self, *a): pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}/v1"
        try:
            self.assertEqual(env.endpoint_up({"QH_LLM_BASE_URL": base, "QH_LLM_API_KEY": "good-key-123456"}), (True, "HTTP 200"))
            up, detail = env.endpoint_up({"QH_LLM_BASE_URL": base, "QH_LLM_API_KEY": "wrong-key-xxxxxx"}); self.assertEqual((up, detail), (False, "HTTP 401"))
            self.assertTrue(env.wait_for_endpoint({"QH_LLM_BASE_URL": base, "QH_LLM_API_KEY": "good-key-123456"}))
        finally:
            srv.shutdown()
        dead = {"QH_LLM_BASE_URL": "http://127.0.0.1:1/v1", "QH_LLM_API_KEY": "SECRETKEY12345678"}
        up, detail = env.endpoint_up(dead, timeout=2); self.assertFalse(up); self.assertNotIn("SECRETKEY", detail)
        self.assertFalse(env.wait_for_endpoint(dead, max_wait=0))
