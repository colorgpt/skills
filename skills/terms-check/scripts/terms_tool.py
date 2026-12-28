#!/usr/bin/env python3
"""Helpers for reading terms and contracts with quotes you can check. Standard library only.

    python3 terms_tool.py get https://example.com/terms --out terms.txt
    python3 terms_tool.py get contract.html --out contract.txt          # local .html, .txt or .md
    python3 terms_tool.py find terms.txt --topics ai                      # candidate passages to READ
    python3 terms_tool.py find contract.txt --topics contract --words "exclusivity,most favored"
    python3 terms_tool.py verify terms.txt quotes.json                    # every quote word for word?

`get` saves plain text with a header saying where it came from and when.
`find` lists passages that mention a topic. They are candidates to read in context, never
findings: a keyword hit says nothing about whether a clause restricts or permits.
`verify` checks each quote against the saved text. A quote may skip words with "..." (or the
single character ellipsis); each piece must appear, in order.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import politefetch as pf  # noqa: E402

TOPICS = {
    # A website's terms, read for what they say about bots and AI.
    "ai": {
        "scraping": r"\b(robots?|spiders?|scrap(e|er|ers|ing)|crawl(er|ers|ing)?|data[- ]mining|harvest(ing)?|"
                    r"automated (means|systems?|tools?|scripts?|queries|access|devices?|programs?|software|process(es)?))\b",
        "ai_training": r"\b(train(ing)?|fine[- ]tun\w*)\b.{0,90}\b(artificial intelligence|machine learning|language models?|"
                       r"LLMs?|AI|models?|neural)\b|\b(artificial intelligence|machine learning|LLMs?|generative AI)\b.{0,90}\b(train(ing)?|fine[- ]tun\w*)\b",
        "ai_agents": r"\b(AI|artificial intelligence|autonomous|agentic)\s+(agents?|assistants?|shopping|tools?|bots?|browsers?)\b|"
                     r"\bagents?\b.{0,60}\b(on (your|a user's) behalf|acting for)\b|\bbuy[- ]for[- ]me\b",
        "ai_general": r"\b(artificial intelligence|generative AI|large language models?|LLMs?|machine learning)\b",
    },
    # A contract or a service's terms, read for the clauses people regret not reading.
    "contract": {
        "renewal": r"\bauto(matic(ally)?)?[- ]?renew\w*|\brenew(s|al)? (automatically|for (successive|additional))\b|\bevergreen\b",
        "termination": r"\bterminat\w+\b|\bcancel(l?ation|s|led|ling)?\b",
        "fees_and_price_changes": r"\b(fees?|price|pricing|charges?)\b.{0,60}\b(change|increase|adjust|modify)\w*|\blate (fee|charge)s?\b|\bpenalt(y|ies)\b",
        "liability": r"\blimitation of liability\b|\bliabilit(y|ies)\b.{0,60}\b(shall not exceed|limited to|cap)\b|\bconsequential damages\b",
        "indemnity": r"\bindemnif\w+|\bhold harmless\b",
        "your_content_and_ip": r"\b(license|licence)\b.{0,80}\b(your|user|customer) (content|data|materials?)\b|\bassign\w*\b.{0,60}\b(intellectual property|inventions?|rights)\b|\bwork made for hire\b",
        "data_use": r"\b(use|share|sell|disclose)\w*\b.{0,80}\b(your|personal|customer|user) (data|information)\b|\bthird[- ]part(y|ies)\b.{0,60}\b(data|information)\b",
        "confidentiality": r"\bconfidential(ity)?\b|\bnon[- ]disclosure\b",
        "non_compete": r"\bnon[- ]?compet\w+|\bnon[- ]?solicit\w+|\bnot (to )?(compete|solicit)\b",
        "disputes": r"\barbitrat\w+|\bclass[- ]action\b|\bjury trial\b|\bgoverning law\b|\bjurisdiction\b|\bvenue\b",
        "changes_to_terms": r"\b(may|reserve the right to) (change|modify|update|amend)\b.{0,80}\b(terms|agreement)\b",
        "assignment": r"\bassign(ment)?\b.{0,60}\b(this agreement|its rights|without (your )?consent)\b",
    },
}
MAX_PER_TOPIC = 12


# ----------------------------------------------------------------------------- get


def cmd_get(a) -> int:
    src = a.source
    meta = {}
    if re.match(r"^https?://", src, re.I):
        f = pf.Fetcher(user_agent=a.user_agent)
        page = f.fetch(src)
        meta = {"source": src, "final_url": page.final_url, "status": page.status, "fetched_at": page.fetched_at}
        if not page.ok:
            why = page.blocked_by_robots or page.wall or page.error or f"HTTP {page.status}"
            print(f"NOT READ: {src}\n  {why}\n"
                  "Do not work around this. Options: the user opens the page and pastes or saves the text; "
                  "or a public archive copy (Internet Archive, Open Terms Archive), named with its date.")
            return 2
        raw = page.text
        is_html = "html" in page.content_type.lower() or bool(re.search(r"<(html|body|p|div)\b", raw[:5000], re.I))
    else:
        p = Path(src)
        if not p.exists():
            print(f"No such file: {src}")
            return 2
        if p.suffix.lower() == ".pdf":
            print("PDF: extract the text first (for example `pdftotext -layout file.pdf out.txt`, or read the PDF "
                  "yourself and save the text), then run `get` on the .txt file.")
            return 2
        raw = p.read_text(encoding="utf-8", errors="replace")
        is_html = p.suffix.lower() in (".html", ".htm")
        meta = {"source": str(p.name), "read_at": pf._now()}
    text = pf.visible_text(raw) if is_html else raw.replace("\r\n", "\n")
    words = len(text.split())
    meta.update({"words": words, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]})
    header = "".join(f"# {k}: {v}\n" for k, v in meta.items())
    Path(a.out).write_text(header + "\n" + text + "\n", encoding="utf-8")
    note = ""
    if words < 300:
        note = ("\nWARNING: very little text. The page may need JavaScript, or this isn't the full terms. "
                "Don't conclude anything from a partial page.")
    print(f"Saved {words} words to {a.out}{note}\n" + header.rstrip())
    return 0


# ----------------------------------------------------------------------------- find


def body_of(path: str) -> list:
    lines = Path(path).read_text(encoding="utf-8", errors="replace").split("\n")
    while lines and lines[0].startswith("# ") and ":" in lines[0]:
        lines.pop(0)
    return lines


def looks_like_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 90 or s.endswith((".", ",", ";", ":")) and not re.match(r"^\d", s):
        return False
    return bool(re.match(r"^(\d+(\.\d+)*\.?|[A-Z]\.|section \d+|article [\dIVX]+)\s+\S", s, re.I)) or \
        (s.isupper() and len(s.split()) <= 10) or (s.istitle() and len(s.split()) <= 8)


def sentences(text: str) -> list:
    parts = re.split(r"(?<=[.;:!?])\s+(?=[A-Z(\"'\u201c0-9])", text)
    return [p.strip() for p in parts if p.strip()]


def cmd_find(a) -> int:
    lines = body_of(a.file)
    patterns = {}
    for t in a.topics.split(","):
        t = t.strip()
        if t not in TOPICS:
            print(f"Unknown topic set {t!r}; use: {', '.join(TOPICS)}")
            return 2
        patterns.update(TOPICS[t])
    if a.words:
        words = [re.escape(w.strip()) for w in a.words.split(",") if w.strip()]
        patterns["your_words"] = r"\b(" + "|".join(words) + r")\b"
    compiled = {k: re.compile(v, re.I) for k, v in patterns.items()}
    heading = ""
    hits = {k: [] for k in compiled}
    for n, line in enumerate(lines, start=1):
        if looks_like_heading(line):
            heading = line.strip()[:80]
            continue
        for s in sentences(line):
            for k, rx in compiled.items():
                if rx.search(s) and len(hits[k]) < MAX_PER_TOPIC:
                    hits[k].append((n, heading, s))
    total = 0
    for k, found in hits.items():
        if not found:
            continue
        print(f"\n## {k} ({len(found)}{'+' if len(found) == MAX_PER_TOPIC else ''})")
        for n, h, s in found:
            total += 1
            short = s if len(s) <= 400 else s[:400] + " [...]"
            print(f"- line {n}" + (f" under \"{h}\"" if h else "") + f": {short}")
    empty = [k for k, v in hits.items() if not v]
    if empty:
        print(f"\nNo candidates for: {', '.join(empty)} (absence of a keyword is not absence of a rule; skim the headings).")
    print(f"\n{total} candidate passages. Read each one in its section, with the definitions, before marking it.")
    return 0


# ----------------------------------------------------------------------------- verify


def cmd_verify(a) -> int:
    text = "\n".join(body_of(a.file))
    hay = pf.normalize(text)
    data = json.loads(Path(a.quotes).read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else data.get("quotes", [])
    bad = 0
    for i, item in enumerate(items, start=1):
        quote = item if isinstance(item, str) else item.get("quote", "")
        label = item.get("id", i) if isinstance(item, dict) else i
        pieces = [pf.normalize(p) for p in re.split(r"\.\.\.|\u2026|\[\.\.\.\]", quote) if pf.normalize(p).strip(" .")]
        pos, ok, missing = 0, True, ""
        for piece in pieces:
            piece = piece.strip(" .")
            at = hay.find(piece, pos)
            if at < 0:
                ok, missing = False, piece
                break
            pos = at + len(piece)
        words = len(quote.split())
        if ok:
            print(f"OK        {label}: {words} words")
        else:
            bad += 1
            near = ""
            probe = " ".join(missing.split()[:4])
            k = hay.find(probe)
            if k >= 0:
                near = f"\n          closest start in source: \"{text_slice(text, probe)}\""
            print(f"NOT FOUND {label}: \"{missing[:120]}\"{near}")
    print(f"\n{len(items) - bad} of {len(items)} quotes found word for word.")
    return 1 if bad else 0


def text_slice(text: str, probe: str) -> str:
    """The original wording around a normalized probe, for fixing a near-miss quote."""
    norm = pf.normalize(text)
    k = norm.find(probe)
    return norm[k:k + 160] if k >= 0 else ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("get", help="save a page or local file as plain text with its source and date")
    g.add_argument("source")
    g.add_argument("--out", required=True)
    g.add_argument("--user-agent", default=pf.USER_AGENT)
    f = sub.add_parser("find", help="list candidate passages by topic")
    f.add_argument("file")
    f.add_argument("--topics", default="ai", help=f"comma list of: {', '.join(TOPICS)}")
    f.add_argument("--words", help="extra words or phrases to look for, comma separated")
    v = sub.add_parser("verify", help="check quotes word for word")
    v.add_argument("file")
    v.add_argument("quotes", help='JSON list of strings or of {"id", "quote"} objects')
    a = ap.parse_args()
    return {"get": cmd_get, "find": cmd_find, "verify": cmd_verify}[a.cmd](a)


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):  # UTF-8 output on every system, including Windows consoles
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
