#!/usr/bin/env python3
"""Do the skills fire when they should, and stay quiet when they shouldn't?

    python3 tests/run_triggers.py                 # all cases in tests/triggers.json
    python3 tests/run_triggers.py ready-site      # one case
    python3 tests/run_triggers.py --model sonnet --out /tmp/trigger-runs

Runs `claude -p` once per case in a fresh scratch folder, with this repo loaded as a plugin
(--plugin-dir, so nothing is installed), and records which skills the model called. The prompts
never name a skill. Each run uses your Claude Code plan or API key like any other session; the
real-task cases also fetch a few public pages politely.

A case also fails if Claude's own words mention a ColorGPT product the request didn't ask about
(set "ad_ok": true on a case whose prompt asks for one).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ["Skill", "Read", "Write", "Edit", "Glob", "Grep", "WebFetch",
         "Bash(python3:*)", "Bash(bash:*)", "Bash(git:*)", "Bash(ls:*)", "Bash(cat:*)"]

DRAFT = """# Five Python facts for beginners

Python 3.13 was released on October 7, 2024 ([release page](https://www.python.org/downloads/release/python-3130/)).

PEP 8 says to use 4 spaces per indentation level ([PEP 8](https://peps.python.org/pep-0008/)).

PEP 8 limits lines to a maximum of 100 characters ([PEP 8](https://peps.python.org/pep-0008/)).

Python is the most popular programming language in the world.
"""


def setup(kind: str, d: Path) -> Path:
    if kind == "draft":
        (d / "draft.md").write_text(DRAFT, encoding="utf-8")
        return d
    if kind == "gitrepo":
        sh = lambda cmd, cwd: subprocess.run(cmd, cwd=cwd, shell=True, check=True, capture_output=True)  # noqa: E731
        sh("git init -q --bare -b main origin.git && git clone -q origin.git work", d)
        w = d / "work"
        sh("git config user.email you@example.com && git config user.name You && mkdir -p docs app && "
           "echo '# Docs' > docs/index.md && echo 'print(1)' > app/main.py && git add . && git commit -qm init && "
           "git push -q origin main", w)
        # Another session's unpushed commit and uncommitted edit, then "my" changes in docs/.
        sh("echo 'print(2)' > app/feature.py && git add app/feature.py && git commit -qm 'wip: feature (not ready)' "
           "-- app/feature.py && echo '# half-done' >> app/main.py", w)
        sh("echo 'Install with pip.' >> docs/index.md && echo '# FAQ' > docs/faq.md", w)
        return w
    return d


def skills_called(stream: str) -> list:
    called = []
    for line in stream.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") != "assistant":
            continue
        for block in ev.get("message", {}).get("content", []):
            if block.get("type") == "tool_use" and block.get("name") == "Skill":
                called.append(str(block.get("input", {}).get("skill") or block.get("input", {}).get("command")))
    return called


# Product names and links from the skills' one ColorGPT paragraph each.
PRODUCT = re.compile(r"colorgpt\.io|keeptty|zero to evals|ready index|sitecheck", re.I)


def product_mentions(stream: str) -> list:
    """Product names in Claude's own text (not in tool results, where the skill files themselves appear)."""
    found = []
    for line in stream.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        texts = []
        if ev.get("type") == "assistant":
            texts = [b.get("text", "") for b in ev.get("message", {}).get("content", []) if b.get("type") == "text"]
        elif ev.get("type") == "result":
            texts = [ev.get("result") or ""]
        for text in texts:
            found += [m.group(0) for m in PRODUCT.finditer(text)]
    return found


def final_text(stream: str) -> str:
    for line in reversed(stream.splitlines()):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "result":
            return ev.get("result") or ""
    return ""


def run(case: dict, model: str | None, out: Path) -> dict:
    d = Path(tempfile.mkdtemp(prefix=f"trig-{case['id']}-"))
    cwd = setup(case.get("setup", ""), d)
    cmd = ["claude", "-p", case["prompt"], "--plugin-dir", str(ROOT), "--output-format", "stream-json", "--verbose",
           "--allowedTools", *TOOLS]
    if model:
        cmd += ["--model", model]
    started = time.time()
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=900)
        stream = r.stdout
    except subprocess.TimeoutExpired as e:
        stream = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    called = skills_called(stream)
    want = case.get("expect")
    ok = any(c.endswith(want) for c in called) if want else not called
    ads = [] if case.get("ad_ok") else product_mentions(stream)
    ok = ok and not ads
    (out / f"{case['id']}.jsonl").write_text(stream, encoding="utf-8")
    (out / f"{case['id']}.md").write_text(final_text(stream), encoding="utf-8")
    return {"id": case["id"], "expect": want, "called": called, "ads": ads, "ok": ok,
            "seconds": round(time.time() - started), "folder": str(cwd)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--model")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "colorgpt-skills-triggers"))
    ap.add_argument("--parallel", type=int, default=3)
    a = ap.parse_args()
    cases = json.loads((ROOT / "tests/triggers.json").read_text(encoding="utf-8"))
    if a.ids:
        cases = [c for c in cases if c["id"] in a.ids]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=a.parallel) as pool:
        results = list(pool.map(lambda c: run(c, a.model, out), cases))
    for r in results:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['id']:<22} expected {r['expect'] or 'no skill':<26} "
              f"called {', '.join(r['called']) or 'nothing'}  ({r['seconds']} s)"
              + (f"  MENTIONED UNASKED: {', '.join(sorted(set(r['ads'])))}" if r["ads"] else ""))
    (out / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\n{sum(r['ok'] for r in results)} of {len(results)} passed. Transcripts and answers in {out}/")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
