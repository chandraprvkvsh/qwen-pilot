"""Find the model endpoint and key at run time. Nothing here is ever written into the repository.

Lookup order (the first source that supplies BOTH required values wins; sources are never mixed):
  1. the process environment
  2. $QH_ENV_FILE
  3. ./.env.local            (gitignored)
  4. ~/.config/qwen-pilot/env
"""
from __future__ import annotations

import ipaddress
import os
import re
import shlex
from pathlib import Path
from urllib.parse import urlsplit

REQUIRED = ("QH_LLM_BASE_URL", "QH_LLM_API_KEY")
OPTIONAL = ("QH_LLM_MODEL",)
# Other tools use LLM_*; these are accepted only for a QH_LLM_* name that is not set (QH_LLM_* wins).
ALIASES = {"QH_LLM_BASE_URL": "LLM_BASE_URL", "QH_LLM_API_KEY": "LLM_API_KEY", "QH_LLM_MODEL": "LLM_MODEL"}
PLACEHOLDERS = ("paste-your-api-key-here", "your-model-host.example")
_LAN = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")]


class EnvError(Exception):
    """Raised with a message that never contains a credential value."""


def trusted_plain_http_host(host: str) -> bool:
    """Plain http is acceptable only to loopback or a literal private-LAN address, never to a name."""
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or any(ip.version == n.version and ip in n for n in _LAN)


def validate_base_url(raw: str) -> str:
    url = urlsplit(raw)
    try:
        host = url.hostname or ""
        url.port  # raises ValueError for an out-of-range port
    except ValueError:
        raise EnvError("QH_LLM_BASE_URL is not a valid URL") from None
    ok_scheme = url.scheme == "https" or (url.scheme == "http" and trusted_plain_http_host(host))
    if not ok_scheme or not host or url.username or url.password or url.query or url.fragment \
            or not url.path.rstrip("/").endswith("/v1"):
        raise EnvError("QH_LLM_BASE_URL must be https (or http to loopback / a private LAN address) and end in /v1")
    return raw.rstrip("/")


def apply_aliases(found: dict[str, str]) -> dict[str, str]:
    """Fill each unset QH_LLM_* name from its LLM_* alias and drop the alias keys."""
    out = {k: v for k, v in found.items() if k not in ALIASES.values()}
    for local, alias in ALIASES.items():
        if not out.get(local) and found.get(alias):
            out[local] = found[alias]
    return out


def parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or key not in REQUIRED + OPTIONAL + tuple(ALIASES.values()):
            continue  # unknown keys are ignored, never echoed
        value = value.strip()
        if value[:1] in ("'", '"'):
            try:
                tokens = shlex.split(value, comments=True, posix=True)
            except ValueError:
                raise EnvError(f"{path.name}: invalid quoting on line {number}") from None
        else:                                   # unquoted: taken literally (a backslash or # inside a key is data), ' #...' is a comment
            tokens = [re.sub(r"\s+#.*$", "", value)] if value else []
        if len(tokens) != 1 or any(c in tokens[0] for c in "\r\n\x00"):
            raise EnvError(f"{path.name}: expected one value on line {number}")
        out[key] = tokens[0]
    return out


def candidate_sources(cwd: Path | None = None) -> list[tuple[str, Path | None]]:
    cwd = cwd or Path.cwd()
    sources: list[tuple[str, Path | None]] = [("environment", None)]
    if os.environ.get("QH_ENV_FILE"):
        sources.append(("QH_ENV_FILE", Path(os.environ["QH_ENV_FILE"]).expanduser()))
    sources.append((".env.local", cwd / ".env.local"))
    sources.append(("~/.config/qwen-pilot/env", Path.home() / ".config/qwen-pilot/env"))
    return sources


def load_settings(cwd: Path | None = None) -> tuple[dict[str, str], str]:
    """Return (settings, source label). Raises EnvError (no secrets in the message)."""
    for label, path in candidate_sources(cwd):
        if path is None:
            found = apply_aliases({k: os.environ[k] for k in REQUIRED + OPTIONAL + tuple(ALIASES.values()) if os.environ.get(k)})
        elif path.is_file():
            found = apply_aliases(parse_env_file(path))
        else:
            continue
        if not all(found.get(k) for k in REQUIRED):
            continue
        if any(p in found["QH_LLM_BASE_URL"] or p == found["QH_LLM_API_KEY"] for p in PLACEHOLDERS):
            raise EnvError(f"{label}: replace the placeholder URL and key")
        found["QH_LLM_BASE_URL"] = validate_base_url(found["QH_LLM_BASE_URL"])
        found.setdefault("QH_LLM_MODEL", "qwen4-35b")
        return found, label
    raise EnvError("no endpoint found: set QH_LLM_BASE_URL and QH_LLM_API_KEY (see .env.example)")


def redact(text: str, settings: dict[str, str] | None) -> str:
    """Remove the key (and its common fragments) from any text before it is printed or stored."""
    if not settings:
        return text
    key = settings.get("QH_LLM_API_KEY", "")
    if len(key) >= 8:
        text = text.replace(key, "[redacted]")
        text = text.replace(key[:10], "[redacted]")
    return text


def endpoint_up(settings: dict[str, str], timeout: float = 5.0) -> tuple[bool, str]:
    """Cheap reachability probe of the model endpoint (GET /models). Never raises; the detail contains no credential."""
    import urllib.error
    import urllib.request

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    req = urllib.request.Request(settings["QH_LLM_BASE_URL"] + "/models", headers={"Authorization": f"Bearer {settings['QH_LLM_API_KEY']}"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect).open(req, timeout=timeout) as r:
            return r.status == 200, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001 - only the type is reported
        return False, type(e).__name__


def wait_for_endpoint(settings: dict[str, str], max_wait: float = 0, poll: float = 20.0, log=None) -> bool:
    """Block until the endpoint answers or max_wait seconds pass (0 = check once)."""
    import time
    deadline = time.monotonic() + max_wait
    while True:
        up, detail = endpoint_up(settings)
        if up:
            return True
        if time.monotonic() >= deadline:
            return False
        if log:
            log(f"endpoint unreachable ({detail}); waiting")
        time.sleep(poll)
