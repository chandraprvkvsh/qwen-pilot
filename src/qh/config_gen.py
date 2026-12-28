"""Single source of truth for the OpenCode configs. `qh config` regenerates opencode/*.json; a test fails if they drift.

kinds: code (no MCP, fastest start), research (web via SearXNG MCP), default (union; installed as the user's default)."""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OPENCODE_DIR = REPO / "opencode"


def P(action: str, resource: str, effect: str) -> dict:
    return {"action": action, "resource": resource, "effect": effect}


PROVIDER = {"local-qwen": {
    "name": "Local Qwen4 35B-A3B",
    "package": "@opencode/ai/providers/openai-compatible",
    "settings": {"baseURL": "{env:QH_LLM_BASE_URL}", "apiKey": "{env:QH_LLM_API_KEY}", "timeout": False, "chunkTimeout": 600000},
    "models": {"qwen": {
        "modelID": "qwen4-35b", "name": "Qwen4 35B-A3B",
        "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
        "limit": {"context": 262144, "output": 16384},
        "compatibility": {"reasoningField": "reasoning"},
        # reasoning_effort "none" is the only value that truly turns thinking off on this server; sampling = model card (non-thinking)
        "body": {"reasoning_effort": "none", "temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0, "presence_penalty": 1.5},
        "variants": [
            {"id": "low", "body": {"reasoning_effort": "low", "temperature": 1.0, "top_p": 0.95, "presence_penalty": 0.0}},
            {"id": "high", "body": {"reasoning_effort": "high", "temperature": 1.0, "top_p": 0.95, "presence_penalty": 0.0}}]}}}}

SHELL_GUARD = [
    P("shell", "sudo *", "deny"), P("shell", "rm *", "ask"), P("shell", "git push *", "ask"), P("shell", "git commit *", "ask"),
    P("shell", "git reset --hard *", "ask"), P("shell", "git clean *", "ask"), P("shell", "* | sh", "ask"), P("shell", "* | bash", "ask"),
    # network from a shell is a second way onto the web: a person decides
    P("shell", "curl *", "ask"), P("shell", "wget *", "ask"), P("shell", "nc *", "ask"), P("shell", "*://*", "ask"),
    P("shell", "*urllib*", "ask"), P("shell", "*urlopen*", "ask"), P("shell", "*fetch(*", "ask"),
    # the key and the private config directories are not readable by any agent (pattern rules, not a sandbox)
    P("shell", "*~/.config*", "deny"), P("shell", "*$HOME/.config*", "deny"), P("shell", "*/.config/*", "deny"),
    P("shell", "*qwen-pilot*", "deny"), P("shell", "*QH_LLM_API_KEY*", "deny"),
    P("shell", "*.env", "deny"), P("shell", "*.env *", "deny"), P("shell", "*.env.l*", "deny"), P("shell", "*.env.*", "deny"), P("shell", "*.env.prod*", "deny"),
    P("shell", "*/.ssh/*", "deny"), P("shell", "*/.aws/*", "deny"), P("shell", "printenv*", "deny"), P("shell", "env", "deny"), P("shell", "set", "deny"),
    P("shell", "env *", "deny"), P("shell", "*/env", "deny"), P("shell", "*/env *", "deny"), P("shell", "* | env*", "deny"),
    P("shell", "export*", "deny"), P("shell", "declare*", "deny"), P("shell", "*os.environ*", "deny"), P("shell", "*getenv*", "deny"),
    P("shell", "*process.env*", "deny"), P("shell", "*/proc/*/environ*", "deny"), P("shell", "*~/.s*", "deny"), P("shell", "*~/.a*", "deny"),
]
BASE_PERMS = [P("*", "*", "allow"),
              P("read", "*.env", "deny"), P("read", "*.env.*", "deny"), P("read", "*.env.example", "allow"),
              P("read", "~/.config/**", "deny"), P("read", "~/.ssh/**", "deny"), P("read", "~/.aws/**", "deny"),
              *SHELL_GUARD,
              # web access only for the researcher, so a poisoned page cannot reach an agent that can edit or run commands
              P("webfetch", "*", "deny"), P("searxng_*", "*", "deny"), P("context7_*", "*", "deny"),
              # OpenCode 2.4 lets an agent delegate to a subagent that does NOT inherit the caller's denies (found by a live probe: the researcher
              # read and wrote local files through it), so delegation is off for every harness agent. Harmless on 2.0.x, which has no such tool.
              P("subagent", "*", "deny"), P("task", "*", "deny")]

MCP = {"servers": {
    "searxng": {"type": "local", "command": ["npx", "-y", "mcp-searxng@2.12.0"], "environment": {"SEARXNG_URL": "{env:SEARXNG_URL}"}},
    "context7": {"type": "local", "command": ["npx", "-y", "@upstash/context7-mcp@4.9.6"]}}}

# `execute` (Code Mode) runs JavaScript with a working fetch(): it is a second route to the web that the shell rules do not cover
# (found by a live probe), so the coder has no `execute` at all. Library docs and web lookups go through the researcher.
CODER = {"description": "Writes and fixes code in small, tested steps. No web access.", "mode": "all", "steps": 60,
         "permissions": [P("execute", "*", "deny"), P("webfetch", "*", "deny"), P("searxng_*", "*", "deny"), P("context7_*", "*", "deny"),
                         P("subagent", "*", "deny"), P("task", "*", "deny")]}
REVIEWER = {"description": "Read-only adversarial review of the current changes.", "mode": "all", "steps": 25,
            "permissions": [P("edit", "*", "deny"), P("execute", "*", "deny"), P("webfetch", "*", "deny"), P("searxng_*", "*", "deny"),
                            P("subagent", "*", "deny"), P("task", "*", "deny")]}
RESEARCHER = {"description": "Finds sources on the web and returns claims with exact quotes. Cannot edit files or run commands.",
              "mode": "all", "model": "local-qwen/qwen#low", "steps": 40,
              # no file access at all: a poisoned page cannot make it read local files and leak them in a URL or query
              "permissions": [P("edit", "*", "deny"), P("shell", "*", "deny"), P("read", "*", "deny"), P("grep", "*", "deny"),
                              P("glob", "*", "deny"), P("list", "*", "deny"), P("webfetch", "*", "allow"),
                              P("searxng_*", "*", "allow"), P("context7_*", "*", "allow"),
                              P("worktree_*", "*", "deny"), P("session_*", "*", "deny"), P("subagent", "*", "deny"), P("task", "*", "deny")]}
WRITER = {"description": "Writes a report from verified claims only. Has no tools.", "mode": "all", "steps": 3, "permissions": [P("*", "*", "deny")]}


JUDGE = {"description": "Checks whether each quote states its claim. No tools; thinking on (a table row needs column reasoning).", "mode": "all",
         "model": "local-qwen/qwen#low", "steps": 3, "permissions": [P("*", "*", "deny")]}


def common() -> dict:
    return {
        "$schema": "https://opencode.ai/config.json", "model": "local-qwen/qwen", "enabled_providers": ["local-qwen"],
        "share": "disabled", "snapshots": True, "formatter": True, "websearch": False,
        "watcher": {"ignore": ["node_modules/**", ".venv/**", "dist/**", ".next/**", "__pycache__/**", ".git/**", ".qh/**"]},
        "providers": json.loads(json.dumps(PROVIDER)),
        # The window is 262k but a 3B-active model loses accuracy long before that and a cold 120k prefix costs about a minute.
        "compaction": {"auto": True, "keep": {"tokens": 20000}, "buffer": 144000},
        "tool_output": {"max_lines": 1000, "max_bytes": 30000},
        "permissions": json.loads(json.dumps(BASE_PERMS)),
    }


def build(kind: str, instructions: str = "./instructions/qwen-rules.md") -> dict:
    c = common()
    c["instructions"] = [instructions]
    if kind == "code":
        c["default_agent"] = "coder"
        c["agents"] = {"coder": json.loads(json.dumps(CODER)), "reviewer": dict(REVIEWER)}
    elif kind == "research":
        c["default_agent"] = "researcher"
        c["agents"] = {"researcher": json.loads(json.dumps(RESEARCHER)), "writer": json.loads(json.dumps(WRITER)), "judge": json.loads(json.dumps(JUDGE))}
        c["mcp"] = json.loads(json.dumps(MCP))
    elif kind == "default":
        c["default_agent"] = "coder"
        c["agents"] = {"coder": json.loads(json.dumps(CODER)), "reviewer": dict(REVIEWER),
                       "researcher": json.loads(json.dumps(RESEARCHER)), "writer": json.loads(json.dumps(WRITER)),
                       "judge": json.loads(json.dumps(JUDGE))}
        c["mcp"] = json.loads(json.dumps(MCP))
    else:
        raise ValueError(kind)
    return c


def write_all(directory: Path = OPENCODE_DIR) -> list[Path]:
    paths = []
    for kind in ("code", "research", "default"):
        p = directory / f"opencode.{kind}.json"
        p.write_text(json.dumps(build(kind), indent=2) + "\n")
        paths.append(p)
    return paths
