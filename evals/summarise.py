#!/usr/bin/env python3
"""Summarise evals/results/*.json into a table: python3 evals/summarise.py [label-substring ...]"""
import glob, json, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
want = sys.argv[1:]
rows = []
for f in sorted(glob.glob(str(ROOT / "evals/results/*.json"))):
    d = json.load(open(f))
    if isinstance(d, list):                      # the earliest runs wrote a bare list
        meta, res = {"opencode": "?", "label": "", "single_shot": False}, d
    else:
        meta, res = d["meta"], d["results"]
    name = Path(f).stem
    if want and not any(w in name for w in want):
        continue
    kinds = sorted({r["kind"] for r in res})
    ok = sum(1 for r in res if r.get("pass") or (r.get("visible_pass") and r.get("hidden_pass")))
    secs = [r["seconds"] for r in res if r.get("seconds")]
    rows.append((name, meta.get("opencode", "?"), "single-shot" if meta.get("single_shot") else "harness", "+".join(kinds), f"{ok}/{len(res)}",
                 f"{statistics.median(secs):.0f}s" if secs else "-"))
w = [max(len(str(r[i])) for r in rows + [("run", "opencode", "mode", "kinds", "passed", "median")]) for i in range(6)]
fmt = "  ".join(f"{{:<{x}}}" for x in w)
print(fmt.format("run", "opencode", "mode", "kinds", "passed", "median")); print(fmt.format(*["-" * x for x in w]))
for r in rows:
    print(fmt.format(*r))
