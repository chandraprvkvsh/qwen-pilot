"""Pre-flight checks. Never prints a credential."""
from __future__ import annotations

import json
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .env import EnvError, load_settings
from .config_gen import OPENCODE_DIR


def _get(url: str, key: str | None = None, timeout: int = 10) -> tuple[int, str]:
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):   # a redirect could carry the Authorization header to another origin
            return None
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"} if key else {})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect).open(req, timeout=timeout) as r:
            return r.status, r.read(200_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001 - report the type only
        return 0, type(e).__name__


def quick_tunnel_warning(base_url: str) -> str | None:
    """Offline check: a trycloudflare.com host is a rotating quick tunnel that changes on restart."""
    host = (urlsplit(base_url).hostname or "").lower().rstrip(".")
    if host == "trycloudflare.com" or host.endswith(".trycloudflare.com"):
        return "looks like a rotating quick-tunnel host (trycloudflare.com); the URL changes when the tunnel restarts, use a named tunnel or a stable host"
    return None


def doctor(cwd: Path) -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    oc = shutil.which("opencode")
    out.append(("opencode installed", bool(oc), oc or "not on PATH"))
    for f in ("opencode.code.json", "opencode.research.json", "opencode.default.json"):
        try:
            json.loads((OPENCODE_DIR / f).read_text())
            out.append((f"{f} valid JSON", True, ""))
        except Exception as e:  # noqa: BLE001
            out.append((f"{f} valid JSON", False, type(e).__name__))
    try:
        settings, source = load_settings(cwd)
    except EnvError as e:
        out.append(("endpoint settings", False, str(e)))
        return out
    out.append(("endpoint settings", True, f"from {source} (key not shown)"))
    if source == ".env.local":
        out.append(("key outside the agent's work dir", False,
                    "the key is in ./.env.local, which an agent working in this directory could read; use ~/.config/qwen-pilot/env"))
    warning = quick_tunnel_warning(settings["QH_LLM_BASE_URL"])
    if warning:
        out.append(("endpoint host is stable", False, warning))
    code, body = _get(settings["QH_LLM_BASE_URL"] + "/models", settings["QH_LLM_API_KEY"])
    model = settings["QH_LLM_MODEL"]
    out.append(("endpoint reachable", code == 200, f"HTTP {code}" if code else body))
    out.append(("model listed", code == 200 and model in body, model))
    sx = settings.get("SEARXNG_URL") or "http://127.0.0.1:8888"
    code, _ = _get(sx + "/search?q=test&format=json", None, 10)
    out.append(("search (SearXNG) reachable", code == 200, sx if code == 200 else f"{sx}: HTTP {code}; research will not work"))
    out.append(("npx available (MCP servers)", bool(shutil.which("npx")), ""))
    return out
