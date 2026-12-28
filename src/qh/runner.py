"""Run one OpenCode agent headlessly against the local model and return its final text."""
from __future__ import annotations

import atexit
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config_gen import OPENCODE_DIR, REPO
from .env import EnvError, endpoint_up, load_settings, redact
from .proxy import KeyProxy

DEFAULT_TIMEOUT = 900  # seconds; a cold prompt prefix costs ~20 s of prefill, a long task several minutes


class EndpointDown(Exception):
    """The model endpoint is unreachable. Raised instead of burning repair rounds on a dead server."""


@dataclass
class RunResult:
    text: str = ""
    tool_calls: int = 0
    seconds: float = 0.0
    returncode: int = 0
    timed_out: bool = False
    events: int = 0
    stderr: str = ""
    tools: list[str] = field(default_factory=list)
    tool_log: list[dict] = field(default_factory=list)   # [{tool, status, input, output}] for audits and security probes
    version: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and bool(self.text.strip())


def with_budget(prompt: str, tool_calls: int, extra: str = "") -> str:
    """Qwen follows the LAST instruction best, and a step cap alone ends a run with no text.
    So the budget goes at the very end of the prompt, together with what to write when it is reached."""
    return (f"{prompt.rstrip()}\n\nBUDGET (follow exactly): use at most {tool_calls} tool calls in total. "
            f"Never re-read a range you already read. After the {tool_calls}th call, or as soon as you can answer, "
            f"write the final answer immediately and list anything you did not check under 'Not checked'. {extra}".strip())


def opencode_binary() -> str:
    path = os.environ.get("QH_OPENCODE") or shutil.which("opencode")
    if not path:
        raise EnvError("opencode not found on PATH (set QH_OPENCODE to its full path)")
    return path


ENV_ALLOW = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "TERM", "LANG", "TMPDIR", "TZ", "COLORTERM", "SSL_CERT_FILE", "SSL_CERT_DIR",
             "NODE_EXTRA_CA_CERTS", "SEARXNG_URL", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"}
ENV_ALLOW_PREFIX = ("LC_", "OPENCODE_", "npm_config_", "NODE_", "XDG_")

_PROXIES: dict[tuple[str, str], KeyProxy] = {}


def proxied(settings: dict[str, str]) -> dict[str, str]:
    """Settings the AGENT sees: a local proxy URL and a throw-away token. The real key stays in this process."""
    k = (settings["QH_LLM_BASE_URL"], settings["QH_LLM_API_KEY"])
    if k not in _PROXIES:
        _PROXIES[k] = KeyProxy(*k)
        atexit.register(_PROXIES[k].close)
    px = _PROXIES[k]
    safe = {n: v for n, v in settings.items() if n not in ("QH_LLM_BASE_URL", "QH_LLM_API_KEY")}
    return {**safe, "QH_LLM_BASE_URL": px.url, "QH_LLM_API_KEY": px.token}


def kill_tree(pid: int) -> None:
    """Kill a process and every descendant, even those that left its process group (MCP servers do)."""
    try:
        out = subprocess.run(["ps", "-eo", "pid=,ppid="], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    if not out.strip():                       # minimal Linux images have no `ps`: read /proc instead
        lines = []
        for d in os.listdir("/proc") if os.path.isdir("/proc") else []:
            if d.isdigit():
                try:
                    stat = open(f"/proc/{d}/stat").read()
                    lines.append(f"{d} {stat.rsplit(')', 1)[1].split()[1]}")
                except (OSError, IndexError):
                    continue
        out = "\n".join(lines)
    kids: dict[int, list[int]] = {}
    for line in out.splitlines():
        try:
            a, b = (int(x) for x in line.split())
        except ValueError:
            continue
        kids.setdefault(b, []).append(a)
    order, stack = [], [pid]
    while stack:
        cur = stack.pop()
        order.append(cur)
        stack.extend(kids.get(cur, []))
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in reversed(order):
            try:
                os.kill(p, sig)
            except (ProcessLookupError, PermissionError):
                pass
        time.sleep(0.5)


def build_env(settings: dict[str, str], kind: str, base: dict[str, str] | None = None, hermetic: bool = True,
              cwd: Path | None = None) -> dict[str, str]:
    src = base if base is not None else os.environ
    env = {k: v for k, v in src.items() if k in ENV_ALLOW or k.startswith(ENV_ALLOW_PREFIX)}   # the agent's shell inherits only this
    env.update(settings)
    env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"      # the model route is local: never hand the token to an HTTP proxy
    if cwd is not None:
        env["PWD"] = str(cwd)  # OpenCode reads PWD, not only the process cwd: without this it works in the caller's directory
    env["OPENCODE_CONFIG"] = str(OPENCODE_DIR / f"opencode.{kind}.json")
    env["OPENCODE_CONFIG_DIR"] = str(OPENCODE_DIR)
    env.setdefault("SEARXNG_URL", "http://127.0.0.1:8888")
    env["OPENCODE_DISABLE_AUTOUPDATE"] = "1"
    if hermetic:
        # Do not inherit the user's global OpenCode config: the harness must behave the same on every machine.
        env["XDG_CONFIG_HOME"] = str(Path(tempfile.gettempdir()) / "qh-empty-xdg-config")
        Path(env["XDG_CONFIG_HOME"]).mkdir(parents=True, exist_ok=True)
    return env


def parse_events(stdout: str, log: list[dict] | None = None) -> tuple[str, int, int, list[str]]:
    """Return (final assistant text, tool call count, event count, tool names) from `--format json` output."""
    texts: dict[str, list[str]] = {}
    order: list[str] = []
    tools: dict[str, str] = {}
    events = 0
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        events += 1
        part = ev.get("part") or {}
        ptype = part.get("type") or ev.get("type")
        if ptype == "text" and part.get("text"):
            mid = part.get("messageID", "")
            if mid not in texts:
                texts[mid] = []
                order.append(mid)
            texts[mid].append(part["text"])
        elif ptype and "tool" in str(ptype):
            key = part.get("id") or part.get("callID") or str(len(tools))
            tools[key] = str(part.get("tool") or part.get("name") or "tool")
            st = part.get("state") or {}
            if log is not None and isinstance(st, dict):
                log[:] = [e for e in log if e.get("id") != key]          # the same call is reported several times; keep the last state
                log.append({"id": key, "tool": tools[key], "status": st.get("status"), "input": json.dumps(st.get("input"))[:600],
                            "output": str(st.get("output") or st.get("error") or "")[:1500]})
    final = "".join(texts[order[-1]]) if order else ""
    return final, len(tools), events, list(tools.values())


_VERSION: dict[str, str] = {}


def opencode_version() -> str:
    b = opencode_binary()
    if b not in _VERSION:
        try:
            _VERSION[b] = subprocess.run([b, "--version"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            _VERSION[b] = "unknown"
    return _VERSION[b]


def run_agent(agent: str, prompt: str, *, cwd: Path, kind: str = "code", timeout: int = DEFAULT_TIMEOUT,
              model: str | None = None, settings: dict[str, str] | None = None, hermetic: bool = True,
              isolate_key: bool = True) -> RunResult:
    if settings is None:
        settings, _ = load_settings(cwd)
    agent_settings = proxied(settings) if (isolate_key and os.environ.get("QH_ISOLATE_KEY", "1") != "0") else settings
    cmd = [opencode_binary(), "run", "--standalone", "--agent", agent, "--format", "json"]
    if model:
        cmd += ["--model", model]
    cmd.append(prompt)
    start = time.time()
    # Output goes to files, not pipes: a grandchild (an MCP server) that outlives the kill would otherwise hold a pipe open forever.
    with tempfile.TemporaryFile("w+", errors="replace") as fout, tempfile.TemporaryFile("w+", errors="replace") as ferr:
        proc = subprocess.Popen(cmd, cwd=str(cwd), env=build_env(agent_settings, kind, hermetic=hermetic, cwd=cwd), stdin=subprocess.DEVNULL,
                                stdout=fout, stderr=ferr, text=True, start_new_session=True)
        timed_out = False
        try:
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL if timed_out else signal.SIGTERM)   # MCP servers started by this run die with it
            except (ProcessLookupError, PermissionError):
                pass
            if timed_out or proc.poll() is None:
                kill_tree(proc.pid)
                proc.wait()
        fout.seek(0); ferr.seek(0)
        out, err = fout.read(), ferr.read()
    tool_log: list[dict] = []
    text, calls, events, tools = parse_events(out, tool_log)
    if not text.strip() and calls == 0:                       # nothing came back: distinguish a dead endpoint from a model that said nothing
        up, detail = endpoint_up(settings)
        if not up:
            raise EndpointDown(f"model endpoint unreachable ({detail})")
    return RunResult(tool_log=[{k: redact(str(v), settings) for k, v in e.items()} for e in tool_log], version=opencode_version(), text=redact(text, settings), tool_calls=calls, seconds=round(time.time() - start, 1),
                     returncode=proc.returncode or 0, timed_out=timed_out, events=events,
                     stderr=redact(err[-2000:], settings), tools=tools)

