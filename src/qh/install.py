"""Make the harness the user's default OpenCode setup. Backs up first, keeps every setting and agent the harness does not manage,
and never writes a credential (the config only holds {env:QH_LLM_*} references)."""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .config_gen import REPO, build

MANAGED_TOP = ("model", "enabled_providers", "share", "snapshots", "formatter", "websearch", "watcher", "providers",
               "tool_output", "permissions", "default_agent", "instructions")
MANAGED_AGENTS = ("coder", "reviewer", "researcher", "writer", "judge")
LINKED_AGENT_FILES = ("coder.md", "researcher.md", "writer.md", "judge.md")  # reviewer.md is left alone if the user already has one


def _strip_comments(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1]); i += 2; continue
            if c == '"':
                in_str = False
            i += 1; continue
        if c == '"':
            in_str = True; out.append(c); i += 1; continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        out.append(c); i += 1
    return "".join(out)


def _strip_trailing_commas(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1]); i += 2; continue
            if c == '"':
                in_str = False
            i += 1; continue
        if c == '"':
            in_str = True; out.append(c); i += 1; continue
        if c == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1; continue
        out.append(c); i += 1
    return "".join(out)


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments, then trailing commas (so a comment between a comma and the bracket is handled)."""
    return _strip_trailing_commas(_strip_comments(text))


def load_jsonc(path: Path) -> dict:
    return json.loads(strip_jsonc(path.read_text()))


def merge(old: dict, new: dict) -> dict:
    out = json.loads(json.dumps(old))
    for k in MANAGED_TOP:
        if k in new:
            out[k] = new[k]
    if not isinstance(out.get("mcp"), dict):
        out["mcp"] = {}
    if not isinstance(out["mcp"].get("servers"), dict):
        out["mcp"]["servers"] = {}
    out["mcp"]["servers"].update(new["mcp"]["servers"])                  # keep the user's own MCP servers, replace ours by name
    if not isinstance(out.get("compaction"), dict):
        out["compaction"] = {}
    comp = out["compaction"]
    comp.update({k: v for k, v in new["compaction"].items()})
    if not isinstance(out.get("agents"), dict):
        out["agents"] = {}
    agents = out["agents"]
    for name in MANAGED_AGENTS:
        agents[name] = new["agents"][name]
    out.setdefault("$schema", new["$schema"])
    return out


def install(opencode_dir: Path, dry_run: bool = False) -> list[str]:
    log: list[str] = []
    if not dry_run:
        opencode_dir.mkdir(parents=True, exist_ok=True)
    cfg = (opencode_dir / "opencode.json")
    if cfg.is_symlink():
        cfg = cfg.resolve()                         # write through a dotfile-manager symlink instead of replacing it
    rules_link = opencode_dir / "qwen-pilot.md"
    new = build("default", instructions=str(rules_link))
    old = load_jsonc(cfg) if cfg.exists() else {}
    merged = merge(old, new)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    if cfg.exists():
        backup = opencode_dir / f"opencode.json.backup-{stamp}"
        log.append(f"backup: {backup.name}")
        if not dry_run:
            shutil.copy2(cfg, backup)
    log.append("write: opencode.json (providers, permissions, MCP, agents coder/reviewer/researcher/writer/judge, default_agent=coder)")
    if not dry_run:
        tmp = cfg.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(merged, indent=2) + "\n")
        os.replace(tmp, cfg)
    target = REPO / "opencode" / "instructions" / "qwen-rules.md"
    if rules_link.exists() or rules_link.is_symlink():
        if rules_link.is_symlink() and Path(os.readlink(rules_link)) == target:
            log.append("rules: already linked")
        else:
            log.append(f"rules: old file kept as qwen-pilot.md.backup-{stamp}, now linked to the repo")
            if not dry_run:
                os.replace(rules_link, opencode_dir / f"qwen-pilot.md.backup-{stamp}")
                rules_link.symlink_to(target)
    else:
        log.append("rules: linked")
        if not dry_run:
            rules_link.symlink_to(target)
    agents_dir = opencode_dir / "agents"
    if not dry_run:
        agents_dir.mkdir(exist_ok=True)
    for name in LINKED_AGENT_FILES:
        link, src = agents_dir / name, REPO / "opencode" / "agents" / name
        if link.is_symlink() and Path(os.readlink(link)) == src:
            continue
        if link.exists() or link.is_symlink():
            log.append(f"agents/{name}: exists, kept as {name}.backup-{stamp}")
            if not dry_run:
                os.replace(link, agents_dir / f"{name}.backup-{stamp}")
        if not dry_run:
            link.symlink_to(src)
        log.append(f"agents/{name}: linked")
    return log
