#!/usr/bin/env python3
"""How ready is a website for AI assistants and agents? A polite, evidence-first check.

    python3 ai_ready_check.py example.com
    python3 ai_ready_check.py https://example.com --sample /blog/some-post --json out.json

It reads at most four public addresses: robots.txt, the home page, /llms.txt and (if you name
one) a sample content page. It obeys robots.txt for itself, waits 3 seconds between requests,
names itself in the User-Agent, and stops at the first bot wall. Standard library only.

Prints a short Markdown report. --json also writes every fact with the request log, so the
report can be checked line by line.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import politefetch as pf  # noqa: E402

# The AI bots whose treatment we report, grouped by what they do, with each maker's own page.
# "user": fetches a page because a person asked an assistant about it just now.
# "search": builds an AI search index, so the site can be found and cited in AI answers.
# "training": collects pages to train models. Blocking these is a fair business choice.
# Tokens checked against the makers' documentation on 2026-12-22.
BOTS = [
    ("ChatGPT-User", "OpenAI", "user", "https://developers.openai.com/api/docs/bots"),
    ("Claude-User", "Anthropic", "user", "https://support.claude.com/en/articles/8896518"),
    ("Perplexity-User", "Perplexity", "user", "https://docs.perplexity.ai/guides/bots"),
    ("Meta-ExternalFetcher", "Meta", "user", "https://developers.facebook.com/docs/sharing/webmasters/web-crawlers"),
    ("MistralAI-User", "Mistral", "user", "https://docs.mistral.ai/robots"),
    ("OAI-SearchBot", "OpenAI", "search", "https://developers.openai.com/api/docs/bots"),
    ("Claude-SearchBot", "Anthropic", "search", "https://support.claude.com/en/articles/8896518"),
    ("PerplexityBot", "Perplexity", "search", "https://docs.perplexity.ai/guides/bots"),
    ("Amazonbot", "Amazon", "search", "https://developer.amazon.com/amazonbot"),
    ("Applebot", "Apple", "search", "https://support.apple.com/en-us/119829"),
    ("DuckAssistBot", "DuckDuckGo", "search", "https://duckduckgo.com/duckduckgo-help-pages/results/duckassistbot"),
    ("GPTBot", "OpenAI", "training", "https://developers.openai.com/api/docs/bots"),
    ("ClaudeBot", "Anthropic", "training", "https://support.claude.com/en/articles/8896518"),
    ("Google-Extended", "Google", "training", "https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers"),
    ("Applebot-Extended", "Apple", "training", "https://support.apple.com/en-us/119829"),
    ("Meta-ExternalAgent", "Meta", "training", "https://developers.facebook.com/docs/sharing/webmasters/web-crawlers"),
    ("CCBot", "Common Crawl", "training", "https://commoncrawl.org/ccbot"),
    # Search engines whose indexes feed AI answers, and the rules for every bot a site doesn't name.
    ("Googlebot", "Google", "engine", ""),
    ("Bingbot", "Microsoft", "engine", ""),
    ("*", "any bot not named", "other", ""),
]
POINTS = {"user": 3, "search": 2, "engine": 2, "other": 2, "training": 1}
PURPOSE = {"user": "fetches a page when a person asks", "search": "AI search index", "training": "AI training",
           "engine": "search engine (feeds AI answers)", "other": "rules for unnamed bots"}

TERMS_TEXT = re.compile(r"^(terms|terms of (use|service)|terms (&|and) conditions|conditions of use|user agreement|"
                        r"legal terms|terms of sale|legal)$", re.I)
TERMS_PATH = re.compile(r"terms|conditions|user-agreement|legal/(tos|terms)|\btos\b", re.I)
API_TEXT = re.compile(r"\b(api|apis|developers?|developer (portal|platform|docs)|mcp|model context protocol|"
                      r"openapi|sdks?|integrations?|build with)\b", re.I)
API_HOST = re.compile(r"^(api|apis|developer|developers|mcp)\.", re.I)
API_PATH = re.compile(r"/(api|apis|developers?|dev-?portal|mcp|openapi|sdk)(/|$|\.)", re.I)
SKIP_SAMPLE = re.compile(r"login|signin|sign-in|account|cart|checkout|search|privacy|terms|cookie|legal|help|contact|"
                         r"careers|jobs|\.(png|jpe?g|gif|svg|pdf|zip)$", re.I)


def site_host(url: str) -> str:
    h = urllib.parse.urlsplit(url).hostname or ""
    return h[4:] if h.startswith("www.") else h


def same_site(url: str, host: str) -> bool:
    h = urllib.parse.urlsplit(url).hostname or ""
    return h == host or h.endswith("." + host)


def pick_sample(page_links: list, host: str) -> str | None:
    """A typical content page from the home page's links: same site, two path levels deep."""
    for url, _text in page_links:
        p = urllib.parse.urlsplit(url)
        if not same_site(url, host):
            continue
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 2 and not SKIP_SAMPLE.search(p.path):
            return p.path
    return None


def llms_verdict(page) -> dict:
    """llms.txt (llmstxt.org): plain Markdown whose first line is an H1 with the site's name."""
    if page is None:
        return {"state": "not checked"}
    if page.blocked_by_robots:
        return {"state": "not checked", "why": page.blocked_by_robots}
    if page.wall or page.error:
        return {"state": "not checked", "why": page.wall or page.error}
    if page.status in (404, 410):
        return {"state": "none", "why": f"HTTP {page.status}"}
    if page.status and page.status >= 400:
        return {"state": "not checked", "why": f"HTTP {page.status}"}
    body = page.text.lstrip("\ufeff").strip()
    if re.match(r"<(!doctype|html)", body, re.I) or "html" in page.content_type.lower():
        return {"state": "none", "why": "an HTML page is served at that address, not an llms.txt file"}
    first = next((ln.strip() for ln in body.splitlines() if ln.strip()), "")
    links = len(re.findall(r"\[[^\]]+\]\([^)]+\)", body))
    if first.startswith("# "):
        return {"state": "valid", "title": first[2:].strip()[:80], "links": links, "bytes": len(body.encode())}
    return {"state": "text, not the format", "first_line": first[:80], "bytes": len(body.encode())}


def readability(page) -> dict:
    if page is None or not page.ok:
        why = None if page is None else (page.blocked_by_robots or page.wall or page.error or f"HTTP {page.status}")
        return {"state": "not checked", "why": why}
    text = pf.visible_text(page.text)
    words = len(text.split())
    title = re.search(r"<title[^>]*>(.*?)</title>", page.text, re.I | re.S)
    shell = bool(re.search(r'<div[^>]+id=["\'](root|app|__next|__nuxt)["\'][^>]*>\s*</div>', page.text, re.I))
    if words < 50:
        state = "app shell: almost no text without JavaScript" if shell else "almost no text without JavaScript"
    elif words < 150:
        state = "thin: little text without JavaScript"
    else:
        state = "readable without JavaScript"
    return {"state": state, "words": words, "title": re.sub(r"\s+", " ", title.group(1)).strip()[:100] if title else None,
            "noindex": bool(re.search(r'<meta[^>]+name=["\']robots["\'][^>]+noindex', page.text, re.I))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site", help="domain or URL, e.g. example.com")
    ap.add_argument("--sample", help="path of a typical content page, e.g. /blog/post (default: picked from the home page)")
    ap.add_argument("--json", help="also write every fact and the request log to this file")
    ap.add_argument("--robots-file", help="a robots.txt the user saved from their own browser, when the site walls bots off")
    ap.add_argument("--user-agent", default=pf.USER_AGENT, help="name yourself; keep it honest (default: %(default)s)")
    ap.add_argument("--verbose", action="store_true", help="print each request as it happens")
    a = ap.parse_args()

    base = pf.normalize_site(a.site)
    origin = pf._origin(base)
    host = site_host(base)
    f = pf.Fetcher(user_agent=a.user_agent, verbose=a.verbose)

    robots_info = f.robots_for(origin + "/")
    final_origin = pf._origin(robots_info["final_url"])
    if final_origin != origin:          # e.g. example.com -> www.example.com: check the site people land on
        origin, host = final_origin, site_host(final_origin)
    robots = robots_info["robots"]
    robots_source = "fetched"
    known = robots_info["known"]
    if a.robots_file:
        robots = pf.parse_robots(Path(a.robots_file).read_text(encoding="utf-8", errors="replace"))
        robots_source, known = "saved by the user from a browser", True
    home = f.fetch(origin + "/")
    page_links = pf.links(home.text, home.final_url) if home.ok else []
    sample = a.sample or pick_sample(page_links, host)
    llms = f.fetch(origin + "/llms.txt")

    # Bots
    rows, earned, possible = [], 0.0, 0
    for token, vendor, purpose, source in BOTS:
        pts = POINTS[purpose]
        if not known:
            rows.append({"bot": token, "vendor": vendor, "purpose": purpose, "home": None, "sample": None})
            continue
        h = pf.verdict(robots, token, "/")
        s = pf.verdict(robots, token, sample) if sample else None
        row = {"bot": token, "vendor": vendor, "purpose": purpose, "home": h["allowed"],
               "sample": s["allowed"] if s else None, "named": h["matched_by"] == "named",
               "rule": (h["rule"] if not h["allowed"] else (s["rule"] if s and not s["allowed"] else h["rule"])),
               "source": source}
        rows.append(row)
        possible += pts
        if h["allowed"]:
            earned += pts if (s is None or s["allowed"]) else pts / 2
    crawler_share = round(100 * earned / possible) if known and possible else None

    # Terms and API signs from the home page
    terms = None
    for url, text in page_links:
        if TERMS_TEXT.match(text.strip()):
            terms = url
            break
    if not terms:
        terms = next((u for u, t in page_links if TERMS_PATH.search(urllib.parse.urlsplit(u).path)
                      and not re.search(r"privacy|cookie", u, re.I) and len(t) < 40), None)
    api_signs, seen = [], set()
    for url, text in page_links:
        p = urllib.parse.urlsplit(url)
        hit = API_TEXT.search(text) or API_HOST.search(p.hostname or "") or API_PATH.search(p.path)
        if hit and url not in seen and len(text) < 60:
            seen.add(url)
            api_signs.append({"text": text, "url": url})
    llms_v = llms_verdict(llms)
    if llms_v.get("state") == "valid" and re.search(r"\b(MCP|Model Context Protocol|API)\b", llms.text):
        llms_v["mentions"] = sorted(set(m.upper() if m.lower() == "mcp" else m for m in
                                        re.findall(r"\b(MCP|Model Context Protocol|API)\b", llms.text)))

    facts = {
        "site": origin, "checked_at": f.log[0]["at"] if f.log else None, "user_agent": a.user_agent,
        "robots": {**{k: robots_info.get(k) for k in ("url", "final_url", "status", "found", "known", "keep_out", "wall",
                                                       "html", "error", "crawl_delay")}, "source": robots_source},
        "robots_lines": len(robots_info["text"].splitlines()) if robots_info["text"] else 0,
        "content_signals": robots.content_signals if robots else [],
        "sample_path": sample, "bots": rows, "crawler_access_percent": crawler_share,
        "home": {**home.as_dict(), **readability(home)}, "llms_txt": llms_v,
        "terms_link": terms, "api_signs": api_signs[:12], "requests": f.log,
    }
    if a.json:
        Path(a.json).write_text(json.dumps(facts, indent=2) + "\n", encoding="utf-8")
    print(render(facts))
    return 0


def mark(v) -> str:
    return "-" if v is None else ("allowed" if v else "BLOCKED")


def render(x: dict) -> str:
    r = x["robots"]
    out = [f"# AI readiness: {x['site']}", f"Checked {x['checked_at']} as `{x['user_agent']}`.", ""]
    redirected = f" (via {r['final_url']})" if r.get("final_url") and r["final_url"] != r["url"] else ""
    if r["source"] != "fetched":
        out.append(f"**robots.txt**: read from a copy {r['source']}; the script itself got: "
                   + (r.get("wall") or ("an HTML page" if r.get("html") else f"HTTP {r['status']}")) + ".")
    elif r.get("wall"):
        out.append(f"**robots.txt**: answered with a bot wall ({r['wall']}){redirected}. The rules are UNKNOWN, not open. "
                   f"The file is public: the user can open {r['final_url']} in their own browser, save it, and rerun with --robots-file.")
    elif r.get("html"):
        out.append(f"**robots.txt**: an HTML page was served instead of a rules file{redirected}. The rules are UNKNOWN.")
    elif r["keep_out"]:
        out.append(f"**robots.txt** could not be read ({r.get('error') or 'HTTP ' + str(r['status'])}){redirected}. "
                   "Polite bots must stay out, and the rules are unknown.")
    elif r["found"]:
        out.append(f"**robots.txt**: found ({x['robots_lines']} lines){redirected}.")
    else:
        out.append(f"**robots.txt**: none (HTTP {r['status']}){redirected}. Under RFC 9309 no rules apply, so every bot is allowed.")
    if x["content_signals"]:
        out.append(f"Content-Signal lines: {'; '.join(x['content_signals'])}")
    if x["crawler_access_percent"] is not None:
        out.append(f"**AI crawler access: {x['crawler_access_percent']}%** of points (bots that answer people 3, AI search and search engines 2, training 1; blocked only on content pages = half).")
    sample = x["sample_path"]
    out += ["", f"| Bot | Maker | Purpose | Home page | {('Sample ' + sample) if sample else 'Sample page'} | Deciding rule |",
            "|---|---|---|---|---|---|"]
    for b in x["bots"]:
        rule = b.get("rule") or ("no rule matched" if b["bot"] == "*" else "named, no rule matched" if b.get("named") else "falls under *")
        out.append(f"| {b['bot']} | {b['vendor']} | {PURPOSE[b['purpose']]} | {mark(b['home'])} | {mark(b['sample'])} | {rule} |")
    h = x["home"]
    out += ["", f"**Home page**: {h.get('state')}" + (f", {h['words']} words" if h.get("words") is not None else "")
            + (f" ({h['why']})" if h.get("why") else "") + (", marked noindex" if h.get("noindex") else "")]
    lt = x["llms_txt"]
    desc = {"valid": f"valid (\"{lt.get('title')}\", {lt.get('links')} links)", "none": "none"}.get(lt["state"], lt["state"])
    out.append(f"**llms.txt**: {desc}" + (f"; mentions {', '.join(lt['mentions'])}" if lt.get("mentions") else "")
               + (f" ({lt['why']})" if lt.get("why") else ""))
    home_read = h.get("words") is not None
    out.append(f"**Terms link**: {x['terms_link'] or ('none found on the home page' if home_read else 'not checked (home page not read)')}")
    if not home_read:
        out.append("**Signs of an API or MCP**: not checked (home page not read).")
    elif x["api_signs"]:
        out.append("**Signs of an API or MCP** (links on the home page; open one to confirm it's public):")
        out += [f"- {s['text'] or '(no text)'}: {s['url']}" for s in x["api_signs"][:8]]
    else:
        out.append("**Signs of an API or MCP**: none linked from the home page (it may still exist; search the maker's docs).")
    out += ["", f"Requests made: {len(x['requests'])}."]
    return "\n".join(out)


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):  # UTF-8 output on every system, including Windows consoles
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
