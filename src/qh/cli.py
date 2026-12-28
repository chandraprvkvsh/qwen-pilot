"""qh: command line entry point."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import facts
from .env import EnvError, load_settings


def _guard(fn):
    from .runner import EndpointDown
    try:
        return fn()
    except EndpointDown as e:
        print(f"qh: {e}. Try again when the host is back (qh doctor); anything already written to the work directory is kept.", file=sys.stderr)
        raise SystemExit(3)


def _settings(cwd: Path):
    try:
        return load_settings(cwd)[0]
    except EnvError as e:
        print(f"qh: {e}", file=sys.stderr)
        raise SystemExit(2)


def cmd_doctor(a) -> int:
    from .doctor import doctor
    bad = 0
    for name, ok, detail in doctor(Path(a.dir).resolve()):
        print(f"{'OK  ' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
        bad += 0 if ok else 1
    return 1 if bad else 0


def cmd_research(a) -> int:
    from .research import research
    cwd = Path(a.dir).resolve()
    r = _guard(lambda: research(a.question, cwd, _settings(cwd), rounds=a.rounds, timeout=a.timeout, judge=not a.no_judge))
    print(r.report)
    print(f"--\nclaims: {len(r.claims)} (usable {r.usable}), rounds: {r.rounds}, {r.seconds}s, files: {r.out_dir}")
    for n in r.notes:
        print(f"  - {n}")
    return 0 if r.usable else 1


def cmd_code(a) -> int:
    from .code import code
    cwd = Path(a.dir).resolve()
    r = _guard(lambda: code(a.task, cwd, _settings(cwd), test_cmd=a.test, protect=a.protect or [], repair_rounds=a.repair,
                            review=a.review, timeout=a.timeout, harden=not a.no_harden, audit=not a.no_audit))
    print(r.summary)
    print(f"--\npassed: {r.passed}, rounds: {r.rounds_used}, tool calls: {r.tool_calls}, {r.seconds}s, files: {r.out_dir}")
    for n in r.notes:
        print(f"  - {n}")
    if r.review:
        print("\nREVIEW\n" + r.review)
    return 0 if r.passed else 1


def cmd_verify(a) -> int:
    try:
        claims = facts.parse_claims(json.loads(Path(a.file).read_text()))
    except (OSError, ValueError) as e:
        print(f"qh: cannot read claims: {type(e).__name__}", file=sys.stderr)
        return 2
    if not claims:
        print("qh: no valid claims in file (expected a JSON array of {claim, evidence:[{url, quote}]})", file=sys.stderr)
        return 2
    facts.verify_claims(claims, allow_private=a.allow_private)
    sys.stdout.write(facts.to_jsonl(claims))
    return 0 if all(facts.usable(c) for c in claims) else 1


def cmd_install(a) -> int:
    from .install import install
    for line in install(Path(a.opencode_dir).expanduser(), dry_run=a.dry_run):
        print(("[dry-run] " if a.dry_run else "") + line)
    return 0


def cmd_config(a) -> int:
    from .config_gen import write_all
    for p in write_all():
        print("wrote", p.name)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="qh", description="Coding + verified-research harness for OpenCode and local Qwen4")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("doctor", help="check opencode, endpoint, model and search"); s.add_argument("--dir", default="."); s.set_defaults(f=cmd_doctor)
    s = sub.add_parser("research", help="research a question; only quote-verified claims reach the report")
    s.add_argument("question"); s.add_argument("--dir", default="."); s.add_argument("--rounds", type=int, default=2)
    s.add_argument("--timeout", type=int, default=600); s.add_argument("--no-judge", action="store_true", help="skip the model check that each quote states its claim")
    s.set_defaults(f=cmd_research)
    s = sub.add_parser("code", help="do a coding task, gated by your test command")
    s.add_argument("task"); s.add_argument("--dir", default="."); s.add_argument("--test", help="test command, e.g. 'python -m unittest'")
    s.add_argument("--protect", action="append", help="glob the agent may not edit (repeatable), e.g. 'tests/*'")
    s.add_argument("--repair", type=int, default=2); s.add_argument("--review", action="store_true")
    s.add_argument("--no-harden", action="store_true", help="skip the edge-case hardening pass")
    s.add_argument("--no-audit", action="store_true", help="skip the spec-rule audit pass")
    s.add_argument("--timeout", type=int, default=900); s.set_defaults(f=cmd_code)
    s = sub.add_parser("verify", help="check claims (json file) against their sources, no model involved")
    s.add_argument("file"); s.add_argument("--allow-private", action="store_true"); s.set_defaults(f=cmd_verify)
    s = sub.add_parser("install", help="make this the default OpenCode setup (backs up first)")
    s.add_argument("--opencode-dir", default="~/.config/opencode"); s.add_argument("--dry-run", action="store_true"); s.set_defaults(f=cmd_install)
    s = sub.add_parser("config", help="regenerate opencode/*.json from the single source"); s.set_defaults(f=cmd_config)
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    raise SystemExit(main())
