"""A tiny local reverse proxy that holds the real API key, so the agent's shell never sees it.

OpenCode is pointed at http://127.0.0.1:<port>/v1 with a random per-run token as its "key". The proxy checks that token, adds the
real Authorization header and streams the upstream answer back. An agent that dumps its environment finds only the throw-away
token, which is useless once the run ends and cannot be used for anything but this one model route."""
from __future__ import annotations

import hmac
import http.client
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade",
       "host", "authorization", "content-length", "accept-encoding", "server", "date"}


MAX_BODY = 32_000_000


class KeyProxy:
    def __init__(self, base_url: str, api_key: str):
        up = urlsplit(base_url)
        self.tls = up.scheme == "https"
        self.host, self.port = up.hostname, up.port or (443 if self.tls else 80)
        self.prefix = up.path.rstrip("/")            # e.g. /v1
        self._key = api_key
        self.token = secrets.token_urlsafe(24)
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"            # close-delimited body: simplest correct streaming
            timeout = 60                             # a stalled or half-open client cannot hold a thread forever

            def log_message(self, *a):
                pass

            def _deny(self, code, msg):
                self.send_response(code); self.send_header("Content-Type", "text/plain"); self.end_headers(); self.wfile.write(msg.encode())

            def _forward(self):
                if not hmac.compare_digest((self.headers.get("Authorization") or "").encode(), f"Bearer {proxy.token}".encode()):
                    return self._deny(401, "bad token")
                if not (self.path == "/v1" or self.path.startswith("/v1/")):
                    return self._deny(404, "only /v1 is proxied")
                low = self.path.lower()
                if ".." in low or "%2e" in low or "%2f" in low or "\\" in self.path or "//" in self.path or not self.path.isascii():
                    return self._deny(400, "path not allowed")
                if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
                    return self._deny(411, "chunked request bodies are not supported")
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self._deny(400, "bad Content-Length")
                if n < 0 or n > MAX_BODY:
                    return self._deny(400, "bad Content-Length")
                body = self.rfile.read(n) if n else None
                headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
                headers["Authorization"] = f"Bearer {proxy._key}"
                if body is not None:
                    headers["Content-Length"] = str(len(body))
                cls = http.client.HTTPSConnection if proxy.tls else http.client.HTTPConnection
                conn = cls(proxy.host, proxy.port, timeout=1800)
                try:
                    conn.request(self.command, proxy.prefix + self.path[len("/v1"):], body, headers)
                    resp = conn.getresponse()
                    self.send_response(resp.status)
                    for k, v in resp.getheaders():
                        if k.lower() not in HOP:
                            self.send_header(k, v)
                    self.end_headers()
                    while True:
                        chunk = resp.read1(8192)
                        if not chunk:
                            break
                        self.wfile.write(chunk); self.wfile.flush()
                except (OSError, http.client.HTTPException):
                    try:
                        self._deny(502, "upstream error")
                    except OSError:
                        pass
                finally:
                    conn.close()

            do_GET = do_POST = do_DELETE = do_PUT = _forward

        class Server(ThreadingHTTPServer):
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def close(self) -> None:
        self.server.shutdown(); self.server.server_close()
