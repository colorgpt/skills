"""Offline tests for every script in the pack, plus checks on the skill files themselves.

    python3 -m unittest discover -s tests -v

No network: web fetching is tested against a server on 127.0.0.1. Standard library only.
"""
from __future__ import annotations

import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
PY = sys.executable
BASH = shutil.which("bash")


def load(skill: str, module: str):
    sys.path.insert(0, str(SKILLS / skill / "scripts"))
    try:
        import importlib
        if module in sys.modules:
            del sys.modules[module]
        return importlib.import_module(module)
    finally:
        sys.path.pop(0)


pf = load("ai-ready-check", "politefetch")


class Robots(unittest.TestCase):
    TXT = """
User-agent: *
Disallow: /private/
Allow: /private/ok$
Disallow: /*.pdf$

User-agent: GPTBot
User-agent: CCBot
Disallow: /

User-agent: Claude-User
Disallow:
"""

    def test_star_rules(self):
        r = pf.parse_robots(self.TXT)
        self.assertTrue(pf.verdict(r, "SomeBot", "/")["allowed"])
        self.assertFalse(pf.verdict(r, "SomeBot", "/private/x")["allowed"])
        self.assertTrue(pf.verdict(r, "SomeBot", "/private/ok")["allowed"])       # longer Allow wins
        self.assertFalse(pf.verdict(r, "SomeBot", "/private/ok/more")["allowed"])  # $ anchors the end
        self.assertFalse(pf.verdict(r, "SomeBot", "/a/b.pdf")["allowed"])
        self.assertTrue(pf.verdict(r, "SomeBot", "/a/b.pdf?x=1")["allowed"])

    def test_named_groups_replace_star(self):
        r = pf.parse_robots(self.TXT)
        v = pf.verdict(r, "CCBot", "/")
        self.assertFalse(v["allowed"])
        self.assertEqual(v["matched_by"], "named")
        self.assertIn("Disallow: /", v["rule"])
        self.assertTrue(pf.verdict(r, "Claude-User", "/private/x")["allowed"])  # empty Disallow allows all

    def test_tie_goes_to_allow_and_robots_txt_always_allowed(self):
        r = pf.parse_robots("User-agent: *\nDisallow: /a\nAllow: /a\n")
        self.assertTrue(pf.verdict(r, "x", "/a")["allowed"])
        self.assertTrue(pf.verdict(pf.parse_robots("User-agent: *\nDisallow: /"), "x", "/robots.txt")["allowed"])

    def test_crawl_delay_and_signals(self):
        r = pf.parse_robots("User-agent: *\nCrawl-delay: 7\nContent-Signal: ai-train=no\n")
        self.assertEqual(pf.crawl_delay(r, "x"), 7.0)
        self.assertEqual(r.content_signals, ["ai-train=no"])


class Walls(unittest.TestCase):
    def test_vendor_script_on_a_normal_page_is_not_a_wall(self):
        body = "<script src='https://js.datadome.co/tags.js'></script><p>" + "word " * 400 + "</p>"
        self.assertIsNone(pf.detect_wall(200, {}, body))

    def test_short_challenge_pages_are_walls(self):
        self.assertIn("DataDome", pf.detect_wall(403, {}, "<script src='https://geo.captcha-delivery.com/x'></script>"))
        self.assertIn("Cloudflare", pf.detect_wall(403, {}, "<title>Just a moment...</title>"))
        self.assertEqual(pf.detect_wall(429, {}, "slow down"), "rate limit (HTTP 429)")
        self.assertIsNotNone(pf.detect_wall(200, {}, "ok", "https://x.com/sitecaptcha.html"))


class Text(unittest.TestCase):
    def test_visible_text_and_normalize(self):
        t = pf.visible_text("<p>Hello&nbsp;<b>world</b></p><script>var x=1</script><p>Bye</p>")
        self.assertEqual(t, "Hello world\nBye")
        self.assertEqual(pf.normalize("It\u2019s \u201cfine\u201d \u2014 ok"), "it's \"fine\" - ok")


class Server:
    """A tiny site on 127.0.0.1 with a robots.txt, for fetch tests."""

    def __init__(self, files: dict):
        self.dir = tempfile.mkdtemp()
        for name, text in files.items():
            p = Path(self.dir, name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=self.dir, **k)  # noqa: E731
        http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        shutil.rmtree(self.dir, ignore_errors=True)


LONG = "<p>" + "filler text here " * 120 + "</p>"


class Fetching(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Server({
            "robots.txt": "User-agent: *\nDisallow: /secret/\n\nUser-agent: GPTBot\nDisallow: /\n",
            "index.html": "<html><head><title>Test site</title></head><body>" + LONG
                          + "<a href='/terms'>Terms of Use</a> <a href='/developers/'>Developers</a>"
                          + "<a href='/blog/2026/post'>Post</a></body></html>",
            "llms.txt": "# Test site\n\n> A test.\n\n- [Docs](/docs)\n",
            "secret/page.html": "<p>hidden</p>",
            "facts.html": "<html><body>" + LONG + "<p>The plan costs $12 per month.</p></body></html>",
        })

    @classmethod
    def tearDownClass(cls):
        cls.s.close()

    def test_robots_obeyed_for_ourselves(self):
        f = pf.Fetcher(pause=0)
        page = f.fetch(self.s.url + "/secret/page.html")
        self.assertIsNotNone(page.blocked_by_robots)
        self.assertEqual([r["url"].rsplit("/", 1)[-1] for r in f.log], ["robots.txt"])  # never asked for the page

    def test_ai_ready_check_end_to_end(self):
        out = Path(tempfile.mkdtemp(), "o.json")
        env = {**os.environ}
        r = subprocess.run([PY, str(SKILLS / "ai-ready-check/scripts/ai_ready_check.py"), self.s.url, "--json", str(out)],
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        x = json.loads(out.read_text(encoding="utf-8"))
        bots = {b["bot"]: b for b in x["bots"]}
        self.assertFalse(bots["GPTBot"]["home"])
        self.assertTrue(bots["Claude-User"]["home"])
        self.assertEqual(x["llms_txt"]["state"], "valid")
        self.assertTrue(x["terms_link"].endswith("/terms"))
        self.assertTrue(any("/developers/" in s["url"] for s in x["api_signs"]))
        self.assertEqual(x["sample_path"], "/blog/2026/post")
        self.assertLess(x["crawler_access_percent"], 100)
        self.assertIn("readable", x["home"]["state"])

    def test_check_claims(self):
        d = Path(tempfile.mkdtemp())
        claims = [
            {"id": "ok", "claim": "It costs $12 a month.", "url": self.s.url + "/facts.html", "proof": "$12 per month"},
            {"id": "num", "claim": "It costs $15 a month.", "url": self.s.url + "/facts.html", "proof": "per month"},
            {"id": "gone", "claim": "x", "url": self.s.url + "/nope.html", "proof": "x"},
            {"id": "robots", "claim": "x", "url": self.s.url + "/secret/page.html", "proof": "hidden"},
            {"id": "missing", "claim": "It is free.", "url": self.s.url + "/facts.html", "proof": "free forever"},
            {"id": "nosrc", "claim": "Trust me."},
        ]
        (d / "claims.json").write_text(json.dumps(claims), encoding="utf-8")
        r = subprocess.run([PY, str(SKILLS / "fact-check-before-publish/scripts/check_claims.py"), str(d / "claims.json"),
                            "--json", str(d / "r.json")], capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(r.returncode, 1)
        got = {x["id"]: x["status"] for x in json.loads((d / "r.json").read_text(encoding="utf-8"))["results"]}
        self.assertEqual(got, {"ok": "FOUND", "num": "CHECK", "gone": "DEAD-LINK", "robots": "BLOCKED",
                               "missing": "MISSING", "nosrc": "NO-SOURCE"})


class Scripted:
    """A server whose answers are scripted per path: {path: (status, headers, body)}."""

    def __init__(self, routes: dict):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(h):
                status, headers, body = routes.get(h.path, (404, {}, "not found"))
                h.send_response(status)
                for k, v in headers.items():
                    h.send_header(k, v.replace("{origin}", self.url))
                h.end_headers()
                h.wfile.write(body.encode())

            def log_message(h, *a):
                pass
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


class RobotsStates(unittest.TestCase):
    def check(self, routes):
        s = Scripted(routes)
        try:
            out = Path(tempfile.mkdtemp(), "o.json")
            subprocess.run([PY, str(SKILLS / "ai-ready-check/scripts/ai_ready_check.py"), s.url, "--json", str(out)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
            return json.loads(out.read_text(encoding="utf-8"))
        finally:
            s.close()

    def test_redirected_robots_is_followed(self):
        x = self.check({"/robots.txt": (301, {"Location": "{origin}/real-robots.txt"}, ""),
                        "/real-robots.txt": (200, {"Content-Type": "text/plain"}, "User-agent: GPTBot\nDisallow: /\n"),
                        "/": (200, {"Content-Type": "text/html"}, LONG)})
        self.assertTrue(x["robots"]["known"])
        self.assertFalse({b["bot"]: b for b in x["bots"]}["GPTBot"]["home"])

    def test_walled_robots_is_unknown_not_open(self):
        x = self.check({"/robots.txt": (403, {}, "<title>Just a moment...</title>"),
                        "/": (200, {"Content-Type": "text/html"}, LONG)})
        self.assertFalse(x["robots"]["known"])
        self.assertIsNone(x["crawler_access_percent"])
        self.assertIn("Cloudflare", x["robots"]["wall"])
        self.assertTrue(all(b["home"] is None for b in x["bots"]))
        self.assertEqual(len(x["requests"]), 1)  # stayed out of the pages

    def test_html_robots_is_unknown(self):
        x = self.check({"/robots.txt": (200, {"Content-Type": "text/html"}, "<!doctype html><html>app</html>")})
        self.assertFalse(x["robots"]["known"])
        self.assertTrue(x["robots"]["html"])

    def test_missing_robots_means_no_rules(self):
        x = self.check({"/": (200, {"Content-Type": "text/html"}, LONG)})
        self.assertTrue(x["robots"]["known"])
        self.assertEqual(x["crawler_access_percent"], 100)


class Terms(unittest.TestCase):
    def test_find_and_verify(self):
        d = Path(tempfile.mkdtemp())
        (d / "t.html").write_text("<h2>4. Use</h2><p>You may not use any robot, spider or scraper to access the "
                                  "Service. You may not use content to train artificial intelligence models.</p>", encoding="utf-8")
        tool = str(SKILLS / "terms-check/scripts/terms_tool.py")
        self.assertEqual(subprocess.run([PY, tool, "get", str(d / "t.html"), "--out", str(d / "t.txt")],
                                        capture_output=True).returncode, 0)
        r = subprocess.run([PY, tool, "find", str(d / "t.txt"), "--topics", "ai"], capture_output=True, text=True, encoding="utf-8")
        self.assertIn("## scraping", r.stdout)
        self.assertIn("## ai_training", r.stdout)
        (d / "q.json").write_text(json.dumps([{"id": "a", "quote": "You may not use any robot \u2026 to access the Service"},
                                              {"id": "b", "quote": "You may not train anything"}]), encoding="utf-8")
        r = subprocess.run([PY, tool, "verify", str(d / "t.txt"), str(d / "q.json")], capture_output=True, text=True, encoding="utf-8")
        self.assertIn("OK        a", r.stdout)
        self.assertIn("NOT FOUND b", r.stdout)
        self.assertEqual(r.returncode, 1)


class Evals(unittest.TestCase):
    ev = load("evals-starter", "evals_starter")

    def test_statistics(self):
        lo, hi = self.ev.wilson(2, 3)
        self.assertAlmostEqual(lo, 0.208, places=2)
        self.assertAlmostEqual(hi, 0.939, places=2)
        self.assertAlmostEqual(self.ev.corrected_rate(0.14, 0.8, 0.9), 0.0571, places=3)
        self.assertIsNone(self.ev.corrected_rate(0.3, 0.5, 0.5))
        self.assertAlmostEqual(self.ev.sign_test(3, 1), 0.625)

    def test_demo_runs(self):
        d = tempfile.mkdtemp()
        r = subprocess.run([PY, str(SKILLS / "evals-starter/scripts/evals_starter.py"), "demo", d + "/ev"],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("caught 2, missed 1, false alarms 1", r.stdout)
        self.assertIn("newly broken: d14", r.stdout)

    def test_init_templates_are_valid_python(self):
        d = Path(tempfile.mkdtemp(), "e")
        subprocess.run([PY, str(SKILLS / "evals-starter/scripts/evals_starter.py"), "init", str(d)], capture_output=True)
        for f in ("app.py", "checks.py", "judges.py"):
            compile((d / f).read_text(encoding="utf-8"), f, "exec")


@unittest.skipUnless(BASH and shutil.which("git") and os.name != "nt", "needs bash and git (Windows: not tested yet)")
class ManyAgents(unittest.TestCase):
    def sh(self, cmd, cwd, ok=True):
        r = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, encoding="utf-8", executable=BASH)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def test_push_only_mine(self):
        t = Path(tempfile.mkdtemp())
        pom = SKILLS / "many-agents-one-repo/scripts/push-only-mine.sh"
        self.sh("git init -q --bare -b main origin.git && git clone -q origin.git work 2>/dev/null", t)
        w = t / "work"
        self.sh("git config user.email t@example.com && git config user.name T && mkdir mine other && "
                "echo a > mine/a.txt && echo old > mine/old.txt && echo o > other/o.txt && git add . && "
                "git commit -qm init && git push -q origin main", w)
        # Another session: an unpushed local commit, and uncommitted work.
        self.sh("echo theirs > other/l.txt && git add other/l.txt && git commit -qm theirs -- other/l.txt && "
                "echo wip >> other/o.txt", w)
        # Mine: an edit, a new file, a deletion.
        self.sh("echo b >> mine/a.txt && echo n > mine/new.txt && rm mine/old.txt", w)
        dry = self.sh(f"bash '{pom}' -m mine --test 'test -f mine/new.txt && ! test -f other/l.txt' mine", w)
        self.assertIn("Dry run", dry.stdout)
        self.assertEqual(self.sh("git --git-dir=../origin.git rev-list --count main", w).stdout.strip(), "1")
        self.sh(f"bash '{pom}' -m mine --yes mine", w)
        files = self.sh("git --git-dir=../origin.git show --name-status --format= main", w).stdout.split()
        self.assertEqual(sorted(files), sorted(["M", "mine/a.txt", "A", "mine/new.txt", "D", "mine/old.txt"]))
        self.assertIn("M other/o.txt", self.sh("git status --short", w).stdout)  # checkout untouched
        self.assertIn("theirs", self.sh("git log --format=%s -1 HEAD", w).stdout)  # their commit still local only
        # The suggested follow-up merges cleanly: the same change is on both sides.
        self.sh("git add -A -- mine && git commit -qm mine -- mine && git merge -q --no-edit origin/main", w)
        # Push, keep editing, push again without merging: its own earlier push is not a conflict.
        self.sh("echo c >> mine/new.txt", w)
        self.sh(f"bash '{pom}' -m mine2 --yes mine", w)
        self.sh("echo d >> mine/new.txt", w)
        self.sh(f"bash '{pom}' -m mine3 --yes mine", w)
        # Someone else changes mine/a.txt from another clone: stop before overwriting it.
        self.sh("git clone -q origin.git other && cd other && git config user.email o@example.com && "
                "git config user.name O && echo X >> mine/a.txt && git commit -qam x && git push -q origin main", t)
        self.sh("echo e >> mine/new.txt", w)
        r = self.sh(f"bash '{pom}' -m mine4 mine", w, ok=False)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("mine/a.txt", r.stderr)
        self.assertNotIn("mine/new.txt", r.stderr)
        # A secret in the change stops it too.
        self.sh("echo 'k = AKIAABCDEFGHIJKLMNOP' > mine/cfg.txt", w)
        r = self.sh(f"bash '{pom}' -m mine5 --allow-upstream mine", w, ok=False)
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)

    def test_disk_guard(self):
        dg = SKILLS / "many-agents-one-repo/scripts/disk-guard.sh"
        self.assertEqual(self.sh(f"bash '{dg}' --check --min-gb 0", ".").returncode, 0)
        self.assertEqual(self.sh(f"bash '{dg}' --check --min-gb 99999999", ".", ok=False).returncode, 1)
        self.assertEqual(self.sh(f"bash '{dg}' --every 1 -- bash -c 'exit 3'", ".", ok=False).returncode, 3)
        self.assertEqual(self.sh(f"bash '{dg}' --min-gb 99999999 -- sleep 5", ".", ok=False).returncode, 75)


class SkillFiles(unittest.TestCase):
    def skill_dirs(self):
        return sorted(p for p in SKILLS.iterdir() if (p / "SKILL.md").exists())

    def test_five_skills(self):
        self.assertEqual(len(self.skill_dirs()), 5)

    def test_frontmatter(self):
        for d in self.skill_dirs():
            text = (d / "SKILL.md").read_text(encoding="utf-8")
            # The description is double-quoted: a bare ": " inside a plain
            # YAML value makes the whole front matter fail to parse.
            m = re.match(r'^---\nname: ([a-z0-9-]+)\ndescription: "([^"\\\n]+)"\n---\n', text)
            self.assertIsNotNone(m, d.name)
            self.assertEqual(m.group(1), d.name)
            self.assertLessEqual(len(m.group(2)), 1024, d.name)
            self.assertNotIn("--", m.group(1))

    def test_no_argument_placeholders(self):
        # Claude Code replaces $0-$9 and $ARGUMENTS inside a skill body.
        for d in self.skill_dirs():
            body = (d / "SKILL.md").read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\$(\d|ARGUMENTS)", body), d.name)

    def test_one_tagged_colorgpt_paragraph(self):
        for d in self.skill_dirs():
            body = (d / "SKILL.md").read_text(encoding="utf-8")
            links = re.findall(r"https?://(?:www\.)?colorgpt\.io[^\s)]*", body)
            self.assertGreaterEqual(len(links), 1, d.name)
            for link in links:
                self.assertIn("ref=skills", link, d.name)

    def test_shared_fetcher_copies_match(self):
        copies = sorted(SKILLS.glob("*/scripts/politefetch.py"))
        self.assertEqual(len(copies), 3)
        self.assertEqual(len({c.read_bytes() for c in copies}), 1)

    def test_nothing_private(self):
        # Home-folder paths and key shapes. (Maintainers also run their own scan for names before publishing.)
        bad = re.compile(r"/Users/[A-Za-z]|/home/[a-z]|C:\\Users\\|sk-ant-|ANTHROPIC_API_KEY=\S|BEGIN [A-Z ]*PRIVATE KEY")
        for p in ROOT.rglob("*"):
            parts = p.relative_to(ROOT).parts
            if ".git" in parts or "__pycache__" in parts:
                continue  # git's own files (CI runners write their home path into .git/config)
            if p.is_file() and p.suffix in (".md", ".py", ".sh", ".json", ".txt", ""):
                text = p.read_text(encoding="utf-8", errors="ignore")
                if p.name == "test_scripts.py":
                    continue
                self.assertIsNone(bad.search(text), f"{p.relative_to(ROOT)}: {bad.search(text)}")


# Built-in Claude Code commands and bundled skills, from https://code.claude.com/docs/en/commands
# (read 2026-12-27). Plugin skills are namespaced, but a clash still confuses people typing a name.
BUILTIN = set("""
access add-dir advisor agents artifacts auto-mode-setup autocompact autofix-pr background big-bets branch btw
buddy bug cd changelog chrome clear color compact config context copy cost desktop diff effort exit export fast
feedback focus fork goal heapdump help hooks ide import init insights install-github-app install-slack-app
keybindings list-agents login logout mcp memory mobile model notifications output-style passes permissions plan
plugin plugin-authoring powerup pr-comments privacy-settings project radio rate-limit-options recap reload-plugins
reload-skills remote-control remote-env rename restart resume review rewind sandbox schedule scroll-speed
security-review setup-bedrock setup-vertex skill-doctor skills stats status statusline stickers stop subtask tags
tasks team-onboarding teleport terminal-setup theme tui ultraplan ultrareview upgrade usage usage-credits vim voice
web-setup workflows
artifact-capabilities artifact-diagramming batch claude-api claude-approvals claude-in-chrome code-review dataviz
debug design design-sync doctor eval-builder fewer-permission-prompts loop motion run run-skill-generator ship
simplify slides steward update-config verify whiteboard workflow-authoring deep-research
""".split())


class Manifests(unittest.TestCase):
    def setUp(self):
        self.plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        self.skills = sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").exists())

    def test_bundle_and_one_plugin_per_skill(self):
        entries = {e["name"]: e for e in self.market["plugins"]}
        self.assertEqual(entries["colorgpt"]["source"], "./")
        for s in self.skills:
            e = entries[f"colorgpt-{s}"]
            self.assertEqual(e["source"], f"./skills/{s}")
        self.assertEqual(len(entries), len(self.skills) + 1)

    def test_one_version_everywhere(self):
        # The docs: never set a version in both plugin.json and its marketplace entry.
        bundle = next(e for e in self.market["plugins"] if e["name"] == "colorgpt")
        self.assertNotIn("version", bundle)
        v = self.plugin["version"]
        for e in self.market["plugins"]:
            if e["name"] != "colorgpt":
                self.assertEqual(e["version"], v, e["name"])
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## {v} ", changelog, "CHANGELOG.md needs an entry for the current version")

    def test_idle_token_budget(self):
        # Every installed skill's name and description load into context on every turn.
        chars = 0
        for s in self.skills:
            text = (SKILLS / s / "SKILL.md").read_text(encoding="utf-8")
            desc = re.search(r'^description: "(.+)"$', text, re.M).group(1)
            self.assertLessEqual(len(desc), 1536, s)  # Claude Code cuts listings at 1,536 characters
            chars += len(s) + len(desc)
        self.assertLessEqual(chars / 4, 600, f"about {chars // 4} tokens idle")

    def test_no_name_clash_with_builtins(self):
        names = set(self.skills) | {e["name"] for e in self.market["plugins"]}
        self.assertEqual(names & BUILTIN, set())


class TriggerTest(unittest.TestCase):
    def test_product_mentions_only_in_claudes_own_words(self):
        sys.path.insert(0, str(ROOT / "tests"))
        try:
            import run_triggers as rt
        finally:
            sys.path.pop(0)
        stream = "\n".join(json.dumps(ev) for ev in [
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "www.colorgpt.io/readiness"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Try keeptty for that."}]}},
            {"type": "result", "result": "All clear."},
        ])
        self.assertEqual(rt.product_mentions(stream), ["keeptty"])


if __name__ == "__main__":
    unittest.main()
