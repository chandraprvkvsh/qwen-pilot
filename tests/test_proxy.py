import http.server, json, threading, unittest, urllib.request, urllib.error
from qh.proxy import KeyProxy
from qh.runner import proxied, _PROXIES


class Upstream(http.server.BaseHTTPRequestHandler):
    seen = []
    def do_POST(self):
        Upstream.seen.append((self.path, self.headers.get("Authorization")))
        n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n)
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Content-Length", str(len(b"data: 1\n\ndata: " + body + b"\n\n"))); self.end_headers()
        self.wfile.write(b"data: 1\n\ndata: " + body + b"\n\n")
    def do_GET(self):
        Upstream.seen.append((self.path, self.headers.get("Authorization"))); self.send_response(200); self.end_headers(); self.wfile.write(b"models")
    def log_message(self, *a): pass


class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = http.server.HTTPServer(("127.0.0.1", 0), Upstream); threading.Thread(target=cls.up.serve_forever, daemon=True).start()
        cls.px = KeyProxy(f"http://127.0.0.1:{cls.up.server_address[1]}/v1", "REAL-KEY-VALUE-123456")

    @classmethod
    def tearDownClass(cls):
        cls.px.close(); cls.up.shutdown()

    def req(self, path, token=None, data=None):
        r = urllib.request.Request(self.px.url.rsplit("/v1", 1)[0] + path, data=data, headers={"Authorization": f"Bearer {token or self.px.token}"})
        return urllib.request.urlopen(r, timeout=10)

    def test_injects_real_key_and_streams(self):
        Upstream.seen.clear()
        body = self.req("/v1/chat/completions", data=b'{"x":1}').read()
        self.assertIn(b'{"x":1}', body); self.assertEqual(Upstream.seen[-1], ("/v1/chat/completions", "Bearer REAL-KEY-VALUE-123456"))

    def test_wrong_token_and_other_paths_refused_and_nothing_forwarded(self):
        Upstream.seen.clear()
        with self.assertRaises(urllib.error.HTTPError) as cm: self.req("/v1/models", token="guess")
        self.assertEqual(cm.exception.code, 401)
        with self.assertRaises(urllib.error.HTTPError) as cm: self.req("/admin")
        self.assertEqual(cm.exception.code, 404)
        for bad in ("/v1/../admin", "/v1/%2e%2e/admin", "/v1//x", "/v1/a%2fb"):
            with self.assertRaises(urllib.error.HTTPError) as cm: self.req(bad)
            self.assertEqual(cm.exception.code, 400, bad)
        self.assertEqual(Upstream.seen, [])

    def test_bad_content_length_and_chunked_refused(self):
        import socket
        host, port = "127.0.0.1", int(self.px.url.split(":")[2].split("/")[0])
        for hdr, want in (("Content-Length: abc", b" 400 "), ("Content-Length: -1", b" 400 "), ("Content-Length: 999999999999", b" 400 "), ("Transfer-Encoding: chunked", b" 411 ")):
            s = socket.create_connection((host, port), timeout=5)
            s.sendall(f"POST /v1/x HTTP/1.0\r\nAuthorization: Bearer {self.px.token}\r\n{hdr}\r\n\r\n".encode()); data = s.recv(200); s.close()
            self.assertIn(want, data.split(b"\r\n")[0] + b" ", hdr)

    def test_agent_settings_hold_no_real_key_or_host(self):
        s = {"QH_LLM_BASE_URL": f"http://127.0.0.1:{self.up.server_address[1]}/v1", "QH_LLM_API_KEY": "REAL-KEY-VALUE-123456", "QH_LLM_MODEL": "m"}
        a = proxied(s)
        self.assertNotIn("REAL-KEY-VALUE-123456", json.dumps(a)); self.assertNotIn(str(self.up.server_address[1]), a["QH_LLM_BASE_URL"])
        self.assertEqual(a["QH_LLM_MODEL"], "m")
        for p in _PROXIES.values(): p.close()
        _PROXIES.clear()


if __name__ == "__main__":
    unittest.main()
