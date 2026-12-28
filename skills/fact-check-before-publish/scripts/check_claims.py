#!/usr/bin/env python3
"""Open the source behind every claim and look for its proof words. Standard library only.

    python3 check_claims.py claims.json
    python3 check_claims.py claims.json --json results.json

claims.json is a list of objects:

    {"id": "c1",
     "claim": "The plan costs $12 a month.",           # the sentence as it will be published
     "url": "https://example.com/pricing",             # or "file": "notes/source.txt" for a saved copy
     "proof": "$12 per month"}                          # exact words on the source that confirm it

Each source is fetched once, politely (robots.txt obeyed, 3 s between requests to a site, an
honest User-Agent, a bot wall ends that site). Statuses:

    FOUND        the proof words are on the page
    FOUND-DATA   found only in the page's scripts or data, not its visible text (read it to be sure)
    CHECK        the proof words are there, but a number in the claim is not near them
    MISSING      the page was read but the proof words aren't there: the claim or the page changed
    DEAD-LINK    the source answered 404 or 410
    UNREADABLE   the page answered but had too little text to judge (often JavaScript-only)
    BLOCKED      robots.txt, a bot wall, an error or a refusal: check it in a browser or archive copy
    NO-SOURCE    the claim has no url or file
    NO-PROOF     the claim has a source but no proof words

Exit code 0 only when every claim is FOUND or FOUND-DATA.
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import politefetch as pf  # noqa: E402

WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
         "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
         "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
         "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100}
NUM = re.compile(r"(?<![\w.])\$?\d[\d,]*(?:\.\d+)?%?")


NAME_BEFORE = re.compile(r"(\b[A-Z]{2,}[a-z]?|\b(?:version|v|Section|Article|Chapter|Part|Rule|Title|Form))[\s-]*$")


def numbers_in(s: str) -> list:
    """Numbers stated as facts. Years, and numbers that are part of a name ("PEP 8", "RFC 9309",
    "Section 4", "Form 1099"), are left to the proof words themselves."""
    out = []
    for m in NUM.finditer(s):
        v = m.group(0).strip("$%").replace(",", "")
        if not v or re.fullmatch(r"(19|20)\d\d", v) or NAME_BEFORE.search(s[:m.start()]):
            continue
        out.append(v)
    return out


def number_near(value: str, window: str) -> bool:
    if re.search(r"(?<![\d.])" + re.escape(value) + r"(?![\d])", window.replace(",", "")):
        return True
    try:
        n = float(value)
    except ValueError:
        return False
    return any(n == w and re.search(r"\b" + word + r"\b", window) for word, w in WORDS.items())


def data_text(page_html: str) -> str:
    """Everything in the page, scripts included, as plain text (some sites keep the article in JSON)."""
    t = re.sub(r"<style\b.*?</style\s*>", " ", page_html, flags=re.I | re.S)
    t = t.replace('\\"', '"').replace("\\u2019", "'").replace("\\u201c", '"').replace("\\u201d", '"').replace("\\n", " ")
    t = re.sub(r"<[^>]+>", " ", t)
    return htmllib.unescape(t)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("claims")
    ap.add_argument("--json", help="write per-claim results here")
    ap.add_argument("--user-agent", default=pf.USER_AGENT)
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()

    claims = json.loads(Path(a.claims).read_text(encoding="utf-8"))
    base_dir = Path(a.claims).resolve().parent
    f = pf.Fetcher(user_agent=a.user_agent, verbose=a.verbose)
    sources: dict = {}

    for c in claims:
        src = c.get("url") or c.get("file")
        if not src or src in sources:
            continue
        if c.get("url"):
            page = f.fetch(c["url"])
            visible = pf.visible_text(page.text) if page.text else ""
            sources[src] = {"page": page, "visible": pf.normalize(visible), "data": pf.normalize(data_text(page.text)),
                            "words": len(visible.split())}
        else:
            p = (base_dir / c["file"]) if not Path(c["file"]).is_absolute() else Path(c["file"])
            text = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
            sources[src] = {"page": None, "visible": pf.normalize(text), "data": "", "words": len(text.split()),
                            "missing_file": not p.exists()}

    results = []
    for c in claims:
        r = {"id": c.get("id"), "claim": c.get("claim", ""), "source": c.get("url") or c.get("file"), "proof": c.get("proof")}
        s = sources.get(r["source"]) if r["source"] else None
        proof = pf.normalize(c.get("proof") or "")
        if not r["source"]:
            r["status"] = "NO-SOURCE"
        elif not proof:
            r["status"] = "NO-PROOF"
        elif s.get("missing_file"):
            r["status"], r["why"] = "BLOCKED", "file not found"
        elif s["page"] is not None and s["page"].status in (404, 410) and not s["page"].wall:
            r["status"], r["why"] = "DEAD-LINK", f"HTTP {s['page'].status}"
        elif s["page"] is not None and not s["page"].ok:
            pg = s["page"]
            r["status"] = "BLOCKED"
            r["why"] = pg.blocked_by_robots or pg.wall or pg.error or f"HTTP {pg.status}"
        elif proof in s["visible"]:
            r["status"] = "FOUND"
        elif proof in s["data"]:
            r["status"] = "FOUND-DATA"
        elif s["words"] < 150:
            r["status"], r["why"] = "UNREADABLE", f"only {s['words']} words of text (JavaScript-only page?)"
        else:
            r["status"] = "MISSING"
        if r["status"] in ("FOUND", "FOUND-DATA"):
            hay = s["visible"] if r["status"] == "FOUND" else s["data"]
            at = hay.find(proof)
            window = hay[max(0, at - 400): at + len(proof) + 400]
            far = [n for n in numbers_in(r["claim"]) if not number_near(n, window)]
            if far:
                r["numbers_not_near_proof"] = far
                r["status"] = "CHECK"
        results.append(r)

    order = ["MISSING", "CHECK", "DEAD-LINK", "BLOCKED", "UNREADABLE", "NO-SOURCE", "NO-PROOF", "FOUND-DATA", "FOUND"]
    for r in sorted(results, key=lambda r: order.index(r["status"])):
        line = f"{r['status']:<11} {r['id']}: {r['claim'][:110]}"
        if r.get("why"):
            line += f"\n            why: {r['why']}"
        if r["status"] in ("MISSING", "CHECK", "DEAD-LINK", "BLOCKED", "UNREADABLE"):
            line += f"\n            source: {r['source']}\n            proof: \"{(r['proof'] or '')[:120]}\""
        if r.get("numbers_not_near_proof"):
            line += f"\n            check: {', '.join(r['numbers_not_near_proof'])} not within 400 characters of the proof words"
        print(line)
    good = sum(r["status"] in ("FOUND", "FOUND-DATA") for r in results)
    print(f"\n{good} of {len(results)} claims found on their sources "
          f"({len(sources)} sources, {len(f.log)} requests, checked {pf._now()[:10]}).")
    if a.json:
        Path(a.json).write_text(json.dumps({"checked": pf._now(), "results": results, "requests": f.log}, indent=2) + "\n",
                                encoding="utf-8")
    return 0 if good == len(results) else 1


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):  # UTF-8 output on every system, including Windows consoles
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
