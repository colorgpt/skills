"""Polite, honest web fetching for the colorgpt/skills scripts. Python 3.9+, standard library only.

The same file ships in every skill that reads the web, so each skill folder works on its own.
tests/test_scripts.py checks that the copies stay identical.

Rules this module enforces, not just promises:
- It names itself. The User-Agent says what it is and links to where it comes from. It never
  pretends to be a browser or another company's bot.
- It reads robots.txt first (RFC 9309) and obeys it for its own name and for "*".
- It waits between requests to the same site (3 seconds, or the site's Crawl-delay up to 30).
- GET only, public pages only, no cookies, no logins.
- A bot wall, CAPTCHA or firewall page ends the visit to that site. It records what it saw and
  never tries to get around it.
"""
from __future__ import annotations

import html
import re
import socket
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

TOKEN = "colorgpt-skills"
USER_AGENT = f"{TOKEN}/1.0 (+https://github.com/colorgpt/skills)"
PAUSE_SECONDS = 3.0
MAX_CRAWL_DELAY = 30.0
MAX_BYTES = 4_000_000
TIMEOUT = 20


# ----------------------------------------------------------------------------- robots.txt


@dataclass
class Rule:
    allow: bool
    path: str
    line: int


@dataclass
class Group:
    agents: list
    rules: list = field(default_factory=list)
    crawl_delay: float | None = None


@dataclass
class Robots:
    groups: list
    sitemaps: list
    content_signals: list


def parse_robots(text: str) -> Robots:
    """Groups start with one or more User-agent lines; the rules after them belong to the group."""
    groups: list = []
    sitemaps: list = []
    signals: list = []
    current = None
    last_was_agent = False
    for i, raw in enumerate(text.lstrip("\ufeff").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if current is None or not last_was_agent:
                current = Group(agents=[])
                groups.append(current)
            current.agents.append(value.lower())
            last_was_agent = True
            continue
        last_was_agent = False
        if key == "sitemap":
            if value:
                sitemaps.append(value)
        elif key == "content-signal":
            if value:
                signals.append(value)
        elif current is None:
            continue  # rules before any User-agent line are ignored
        elif key in ("allow", "disallow"):
            current.rules.append(Rule(key == "allow", value, i))
        elif key == "crawl-delay":
            try:
                current.crawl_delay = max(0.0, float(value))
            except ValueError:
                pass
    return Robots(groups, sitemaps, signals)


def groups_for(robots: Robots, token: str) -> tuple:
    """The groups that apply to a product token: its own named groups, else the "*" groups."""
    t = token.lower()
    named = [g for g in robots.groups if t in g.agents]
    if named:
        return named, "named"
    star = [g for g in robots.groups if "*" in g.agents]
    return star, ("star" if star else "none")


def _pattern(path: str) -> re.Pattern:
    anchored = path.endswith("$")
    body = path[:-1] if anchored else path
    src = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
    return re.compile("^" + src + ("$" if anchored else ""))


def verdict(robots: Robots | None, token: str, path: str) -> dict:
    """May `token` fetch `path`? The longest matching rule wins; on a tie, Allow wins."""
    path = path or "/"
    if robots is None or path == "/robots.txt":
        return {"allowed": True, "matched_by": "none", "rule": None}
    groups, matched_by = groups_for(robots, token)
    best = None
    for g in groups:
        for r in g.rules:
            if not r.path:
                continue  # "Disallow:" with nothing after it allows everything
            if not _pattern(r.path).match(path):
                continue
            length = len(r.path.rstrip("$"))
            best_len = len(best.path.rstrip("$")) if best else -1
            if length > best_len or (length == best_len and r.allow and not best.allow):
                best = r
    rule = f"line {best.line}: {'Allow' if best.allow else 'Disallow'}: {best.path}" if best else None
    return {"allowed": best.allow if best else True, "matched_by": matched_by, "rule": rule}


def crawl_delay(robots: Robots | None, token: str) -> float | None:
    if robots is None:
        return None
    groups, _ = groups_for(robots, token)
    delays = [g.crawl_delay for g in groups if g.crawl_delay is not None]
    return max(delays) if delays else None


# ----------------------------------------------------------------------------- bot walls

_HUMAN_CHECK = re.compile(r"verify (that )?you are (a )?human|are you a robot|not a robot|unusual traffic|"
                          r"automated (queries|requests|access)|press (&|and) hold|security check|"
                          r"checking your browser|bot detection|access to this page has been denied", re.I)
_FIREWALL_PAGE = re.compile(r"unable to authori[sz]e your request|your request (?:has been|was) (?:blocked|denied)|"
                            r"request (?:blocked|rejected)|access (?:to this (?:page|site|resource) )?(?:is |has been )?denied|"
                            r"you (?:don't|do not) have permission to access", re.I)
_WALL_URL = re.compile(r"captcha|/challenge(?:s)?(?:[/.?]|$)|/sorry/index|/blocked(?:[/.?]|$)|/_sec/|/cdn-cgi/challenge", re.I)


def detect_wall(status, headers: dict, body: str, url: str = "") -> str | None:
    """Name the bot wall, CAPTCHA or refusal this response is, or None for a normal page.

    Many sites load a bot-protection script on every normal page, so a vendor's name in the page
    only counts when the page is also short or an error.
    """
    h = {k.lower(): str(v).lower() for k, v in (headers or {}).items()}
    b = body[:200_000]
    server = h.get("server", "")
    words = len(visible_text(b).split())
    short_or_error = (status or 0) >= 400 or words < 200
    path = urllib.parse.urlsplit(url).path + ("?" + urllib.parse.urlsplit(url).query if urllib.parse.urlsplit(url).query else "")
    if url and _WALL_URL.search(path):
        return "CAPTCHA or challenge page (by its address)"
    if h.get("cf-mitigated") == "challenge" or re.search(r"/cdn-cgi/challenge-platform/|cf-browser-verification|<title>just a moment\.\.\.</title>", b, re.I):
        return "Cloudflare challenge"
    if re.search(r"attention required! \| cloudflare|sorry, you have been blocked", b, re.I) and ("cloudflare" in server or re.search("cloudflare", b, re.I)):
        return "Cloudflare block"
    if h.get("x-vercel-mitigated") == "challenge" or re.search(r"vercel security checkpoint", b, re.I):
        return "Vercel security checkpoint"
    if (re.search(r"captcha-delivery\.com|datadome", b, re.I) or "x-datadome" in h or "datadome" in server) and short_or_error:
        return "DataDome CAPTCHA"
    if re.search(r"px-captcha|_pxcaptcha|perimeterx|human security|px-cloud\.net", b, re.I) and short_or_error:
        return "HUMAN (PerimeterX) check"
    if re.search(r"_incapsula_resource|incapsula incident id", b, re.I):
        return "Imperva block"
    if (re.search(r"awswaf|aws-waf-token", b, re.I) or "x-amzn-waf-action" in h) and short_or_error:
        return "AWS WAF challenge"
    if (re.search(r"x-kpsdk|kpsdk", b, re.I) or "x-kpsdk-ct" in h) and short_or_error:
        return "Kasada challenge"
    if status == 403 and re.search(r"access denied", b, re.I) and (re.search(r"reference #|errors\.edgesuite\.net", b, re.I) or "akamai" in server):
        return "Akamai block"
    if re.search(r"g-recaptcha|recaptcha/api\.js|hcaptcha\.com/1/api\.js|challenges\.cloudflare\.com/turnstile", b, re.I) \
            and _HUMAN_CHECK.search(b) and short_or_error:
        return "CAPTCHA"
    if status == 429:
        return "rate limit (HTTP 429)"
    if status == 401:
        return "login required (HTTP 401)"
    if status == 403:
        return "refused (HTTP 403)"
    if _HUMAN_CHECK.search(b) and words < 120 and ((status or 0) >= 400 or re.search("captcha", b, re.I)):
        return "human check"
    if _FIREWALL_PAGE.search(b) and words < 120:
        return "firewall refusal page"
    return None


# ----------------------------------------------------------------------------- text


_DROP = re.compile(r"<(script|style|noscript|svg|template|iframe)\b[^>]*>.*?</\1\s*>", re.I | re.S)
_BLOCK = re.compile(r"</?(p|div|li|ul|ol|h[1-6]|br|tr|td|th|table|section|article|header|footer|nav|main|blockquote|pre|dt|dd)\b[^>]*>", re.I)


def visible_text(page: str) -> str:
    """Readable text of an HTML page: scripts and styles dropped, blocks kept as line breaks."""
    t = re.sub(r"<!--.*?-->", " ", page, flags=re.S)
    t = _DROP.sub(" ", t)
    t = _BLOCK.sub("\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    lines = [re.sub(r"[ \t\r\f\v\u00a0]+", " ", ln).strip() for ln in t.split("\n")]
    return "\n".join(ln for ln in lines if ln)


_QUOTES = {"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
           "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2033": '"',
           "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
           "\u2026": "...", "\u00a0": " ", "\u00ad": ""}


def normalize(s: str) -> str:
    """For word-for-word matching: same letters, ignoring case, curly quotes, dash kinds and spacing."""
    s = unicodedata.normalize("NFKC", s)
    s = "".join(_QUOTES.get(ch, ch) for ch in s)
    return re.sub(r"\s+", " ", s).strip().lower()


def links(page: str, base: str) -> list:
    """(absolute URL, link text) for every <a href> on a page."""
    out = []
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a\s*>", page, re.I | re.S):
        href = re.search(r"""href\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", m.group(1), re.I)
        if not href:
            continue
        raw = html.unescape(next(g for g in href.groups() if g is not None)).strip()
        if raw.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if not text:
            label = re.search(r"""aria-label\s*=\s*["']([^"']+)""", m.group(1), re.I)
            text = label.group(1).strip() if label else ""
        out.append((urllib.parse.urljoin(base, raw), text))
    return out


# ----------------------------------------------------------------------------- fetching


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


@dataclass
class Page:
    url: str
    final_url: str
    status: int | None
    text: str = ""
    content_type: str = ""
    error: str | None = None
    wall: str | None = None
    blocked_by_robots: str | None = None
    fetched_at: str = ""

    @property
    def ok(self) -> bool:
        return self.error is None and self.wall is None and self.blocked_by_robots is None \
            and self.status is not None and self.status < 400

    def as_dict(self) -> dict:
        d = {"url": self.url, "final_url": self.final_url, "status": self.status, "fetched_at": self.fetched_at}
        for k in ("error", "wall", "blocked_by_robots"):
            if getattr(self, k):
                d[k] = getattr(self, k)
        return d


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _decode(raw: bytes, content_type: str) -> str:
    m = re.search(r"charset=([\w-]+)", content_type, re.I)
    if not m:
        m = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", raw[:4000], re.I)
        enc = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    else:
        enc = m.group(1)
    try:
        return raw.decode(enc, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


class Fetcher:
    """One polite visitor. Keeps robots.txt and timing per site, and a log of every request."""

    def __init__(self, user_agent: str = USER_AGENT, pause: float = PAUSE_SECONDS, verbose: bool = False):
        self.user_agent = user_agent
        self.token = user_agent.split("/", 1)[0].strip()
        self.pause = pause
        self.verbose = verbose
        self.robots: dict = {}      # origin -> dict(status, robots, text, keep_out, error)
        self.last: dict = {}        # origin -> time of last request
        self.walled: dict = {}      # origin -> vendor
        self.log: list = []

    # -- low level

    def _wait(self, origin: str) -> None:
        if urllib.parse.urlsplit(origin).hostname in ("127.0.0.1", "localhost", "::1"):
            return  # your own machine (tests): nobody to be polite to
        info = self.robots.get(origin) or {}
        delay = max(self.pause, min(info.get("crawl_delay") or 0.0, MAX_CRAWL_DELAY))
        since = time.monotonic() - self.last.get(origin, -1e9)
        if since < delay:
            time.sleep(delay - since)

    def _get(self, url: str) -> tuple:
        origin = _origin(url)
        self._wait(origin)
        req = urllib.request.Request(url, headers={
            "User-Agent": self.user_agent,
            "Accept": "text/html,text/plain,application/xhtml+xml;q=0.9,*/*;q=0.5",
            "Accept-Encoding": "identity",
        })
        started = time.monotonic()
        status, headers, body, error = None, {}, b"", None
        try:
            with _OPENER.open(req, timeout=TIMEOUT) as r:
                status, headers, body = r.status, dict(r.headers), r.read(MAX_BYTES)
        except urllib.error.HTTPError as e:
            status, headers = e.code, dict(e.headers or {})
            try:
                body = e.read(MAX_BYTES)
            except Exception:
                body = b""
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
            error = f"{type(e).__name__}: {getattr(e, 'reason', e)}"
        self.last[origin] = time.monotonic()
        ms = int((time.monotonic() - started) * 1000)
        self.log.append({"at": _now(), "url": url, "status": status, "ms": ms, **({"error": error} if error else {})})
        if self.verbose:
            print(f"  GET {url} -> {status or error} ({ms} ms)", flush=True)
        headers = {k.lower(): v for k, v in headers.items()}
        return status, headers, body, error

    # -- robots.txt

    def robots_for(self, url: str) -> dict:
        """Read robots.txt once per site, following up to five redirects (RFC 9309).

        Sets "known" only when the rules are known: a real file, or a 4xx that RFC 9309 treats as
        "no rules". A bot wall, an HTML page, a server error or no answer leaves them unknown, and
        unknown means this fetcher stays out of that site's pages.
        """
        origin = _origin(url)
        if origin in self.robots:
            return self.robots[origin]
        final = origin + "/robots.txt"
        status, headers, body, error = None, {}, b"", None
        for _ in range(6):
            status, headers, body, error = self._get(final)
            if status in (301, 302, 303, 307, 308) and headers.get("location") and not error:
                final = urllib.parse.urljoin(final, headers["location"])
                continue
            break
        else:
            error = "too many redirects"
        text = _decode(body, headers.get("content-type", "")) if body else ""
        info = {"url": origin + "/robots.txt", "final_url": final, "status": status, "error": error, "text": "",
                "robots": None, "keep_out": False, "found": False, "known": False, "wall": None, "html": False,
                "crawl_delay": None}
        looks_html = bool(re.match(r"\s*<(!doctype|html|head|body)", text, re.I))
        wall = None if error else detect_wall(status, headers, text, final)
        if error or status is None or status >= 500 or status == 429:
            info["keep_out"] = True  # RFC 9309: unreachable robots.txt means stay out
        elif wall:
            info["wall"], info["keep_out"] = wall, True
        elif 200 <= status < 300 and looks_html:
            info["html"], info["keep_out"] = True, True  # not a robots.txt file: rules unknown
        elif 200 <= status < 300:
            info.update(found=True, known=True, text=text, robots=parse_robots(text))
            info["crawl_delay"] = crawl_delay(info["robots"], self.token)
        elif 400 <= status < 500:
            info["known"] = True  # RFC 9309: "unavailable" (404 and other 4xx) means no rules apply
        else:
            info["keep_out"] = True
        self.robots[origin] = info
        final_origin = _origin(final)
        if final_origin != origin and final.endswith("/robots.txt"):
            self.robots.setdefault(final_origin, info)
        return info

    def may_fetch(self, url: str) -> tuple:
        info = self.robots_for(url)
        if info["keep_out"]:
            why = (f"robots.txt answered with a bot wall ({info['wall']})" if info["wall"] else
                   "robots.txt is an HTML page, not a rules file" if info["html"] else
                   "robots.txt could not be read (server error or no answer)")
            return False, why + ", so the rules are unknown and polite bots stay out"
        p = urllib.parse.urlsplit(url)
        path = (p.path or "/") + (("?" + p.query) if p.query else "")
        v = verdict(info["robots"], self.token, path)
        if not v["allowed"]:
            return False, f"robots.txt asks bots like this one to stay out ({v['rule']})"
        return True, None

    # -- pages

    def fetch(self, url: str, max_redirects: int = 5) -> Page:
        """GET one public page, obeying robots.txt on every host it redirects through."""
        if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
            return Page(url, url, None, error="only http and https addresses are fetched", fetched_at=_now())
        current = url
        for _ in range(max_redirects + 1):
            origin = _origin(current)
            if origin in self.walled:
                return Page(url, current, None, wall=self.walled[origin], fetched_at=_now(),
                            error="this site showed a bot wall earlier in this run, so it is not asked again")
            allowed, why = self.may_fetch(current)
            if not allowed:
                return Page(url, current, None, blocked_by_robots=why, fetched_at=_now())
            status, headers, body, error = self._get(current)
            if error:
                return Page(url, current, None, error=error, fetched_at=_now())
            if status in (301, 302, 303, 307, 308) and headers.get("location"):
                current = urllib.parse.urljoin(current, headers["location"])
                continue
            ctype = headers.get("content-type", "")
            text = _decode(body, ctype)
            page = Page(url, current, status, text=text, content_type=ctype, fetched_at=_now())
            wall = detect_wall(status, headers, text, current)
            if wall:
                page.wall = wall
                self.walled[origin] = wall
            return page
        return Page(url, current, None, error="too many redirects", fetched_at=_now())


def _origin(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    return f"{p.scheme}://{p.netloc}"


def normalize_site(arg: str) -> str:
    """'example.com' -> 'https://example.com/'."""
    arg = arg.strip()
    if not re.match(r"^https?://", arg, re.I):
        arg = "https://" + arg
    p = urllib.parse.urlsplit(arg)
    return f"{p.scheme.lower()}://{p.netloc.lower()}{p.path or '/'}" + (("?" + p.query) if p.query else "")
