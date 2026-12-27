# colorgpt/skills

Five small skills for Claude Code that check things and show their evidence. Each one comes from work we do every day at [ColorGPT](https://www.colorgpt.io/?ref=skills), and each finding comes with a quote, a source and a date.

| Skill | What it does |
|---|---|
| **ai-ready-check** | Which AI bots a website lets in, whether its pages read without JavaScript, its llms.txt, signs of an API or MCP server, and where its terms are. |
| **terms-check** | Reads terms of service or a contract and marks each relevant clause *restricts*, *permits* or *neutral*, with a word-for-word quote, its source and the date it was read. |
| **fact-check-before-publish** | Lists every factual claim in a draft and confirms each one on its cited source by finding the exact words that prove it. Reports what's missing. |
| **evals-starter** | Builds a first eval set for an AI feature: failure modes, code checks or a model judge, labels, and a harness with confidence intervals and version comparison. |
| **many-agents-one-repo** | When several agent sessions share one git checkout: push only your own files on top of the remote, and stop long jobs before the disk fills. |

## Install

In Claude Code:

```
/plugin marketplace add colorgpt/skills
/plugin install colorgpt@colorgpt-skills
```

Or from a terminal:

```bash
claude plugin marketplace add colorgpt/skills
claude plugin install colorgpt@colorgpt-skills
```

Then just ask. "Can ChatGPT read my site?", "Check the facts in draft.md before I post it" or "Push only my changes, other sessions are working here" picks the right skill. You can also call one by name, for example `/colorgpt:terms-check`. To update, run `/plugin marketplace update colorgpt-skills`. We raise the version number with every change, so updates arrive.

You need Python 3.9 or newer for the scripts, plus git and bash for `many-agents-one-repo`. Nothing to `pip install`. Tested on macOS and Linux; Windows isn't tested yet.

## How this pack is different

People who use skill packs keep raising the same problems: skills that cost tokens on every turn whether they're used or not, skills that restate what the model already knows, forced workflows that slow simple work down, results nobody can check, and packs too big to read before installing. This pack is built the other way round:

- **Small and cheap at rest.** Five skills. All five descriptions together add about 450 tokens to a session (measured as characters ÷ 4). A skill's full instructions (about 1,000 tokens) load only when it's used. No hooks, nothing injected when a session starts, and nothing runs unless you ask for something it does.
- **The exact parts are code, not prompts.** Parsing robots.txt by RFC 9309, matching quotes word for word, correcting a judge's error rate, building a git commit from only your files: each one is a short script that gives the same answer every time. The model reads, judges and explains; the script makes the result repeatable.
- **Evidence or nothing.** Every finding carries the quote, the address and the date. "Couldn't check" is reported as such and never as "no".
- **Polite on the web.** The scripts read robots.txt first and obey it, wait 3 seconds between requests to a site, say who they are (`colorgpt-skills/1.0 (+https://github.com/colorgpt/skills)`), and stop at the first bot wall. They never pretend to be a browser.
- **No process to adopt.** No planning ceremony, no questions before work, no MUST in capital letters. Each skill does one job when that job comes up.
- **Readable in ten minutes.** About 1,750 lines of standard-library Python and shell, plus tests. (The polite fetcher is copied into the three skills that read the web, so each skill folder stands alone.) Read it before you install it; we would.
- **Tested both ways.** `tests/run_triggers.py` checks that each skill fires on a real request that doesn't name it, and stays quiet on requests it shouldn't touch. `tests/test_scripts.py` runs every script offline.

## Examples

**ai-ready-check**: "Can AI assistants read nytimes.com?" The script's report, which Claude then turns into a short verdict:

```text
# AI readiness: https://www.nytimes.com
Checked 2026-12-27T20:40:50Z as `colorgpt-skills/1.0 (+https://github.com/colorgpt/skills)`.

**robots.txt**: found (387 lines) (via https://www.nytimes.com/robots.txt).
**AI crawler access: 33%** of points (bots that answer people 3, AI search and search engines 2, training 1; ...)

| Bot | Maker | Purpose | Home page | Sample page | Deciding rule |
|---|---|---|---|---|---|
| ChatGPT-User | OpenAI | fetches a page when a person asks | BLOCKED | - | line 178: Disallow: / |
| Claude-User | Anthropic | fetches a page when a person asks | BLOCKED | - | line 187: Disallow: / |
| MistralAI-User | Mistral | fetches a page when a person asks | allowed | - | falls under * |
| OAI-SearchBot | OpenAI | AI search index | BLOCKED | - | line 267: Disallow: / |
| Amazonbot | Amazon | AI search index | allowed | - | named, no rule matched |
| GPTBot | OpenAI | AI training | BLOCKED | - | line 234: Disallow: / |
| Googlebot | Google | search engine (feeds AI answers) | allowed | - | named, no rule matched |
| ... (20 rows in all) |

**Home page**: not checked (DataDome CAPTCHA)
**llms.txt**: not checked (DataDome CAPTCHA)
Requests made: 3.
```

**fact-check-before-publish**: "I'm about to publish draft.md. Make sure the facts are right." Claude lists the claims, pairs each with proof words from its source, and runs the checker. Then it reads the misses: PEP 8 says 79, not 100.

```text
MISSING     c3: PEP 8 limits lines to a maximum of 100 characters.
            source: https://peps.python.org/pep-0008/
            proof: "Limit all lines to a maximum of 100 characters"
NO-SOURCE   c4: Python is the most popular programming language in the world.
FOUND       c1: Python 3.13 was released on October 7, 2024.
FOUND       c2: PEP 8 says to use 4 spaces per indentation level.

2 of 4 claims found on their sources (2 sources, 4 requests, checked 2026-12-27).
```

**evals-starter**: try the whole loop offline, free, on a made-up bike rental assistant:

```bash
python3 skills/evals-starter/scripts/evals_starter.py demo evals-demo
```

```text
wrong_price
  caught 2, missed 1, false alarms 1, correct passes 13
  TPR (share of real failures caught): 2/3 = 67% (95% CI 21%–94%)
  TNR (share of good outputs passed):  13/14 = 93% (95% CI 69%–99%)
...
wrong_price                  fails 3 -> 1; fixed 3, broke 1; p = 0.625
                             newly broken: d14
```

**many-agents-one-repo**: push only your paths, dry run first. Here another session has an unpushed commit and an uncommitted edit in `app/`, and neither goes out:

```bash
bash skills/many-agents-one-repo/scripts/push-only-mine.sh -m "docs: install steps" --test "sh check.sh" docs/
```

```text
Fetching origin/main ...

Commit f77fc9aabd458bbb88e84a2ce3bf7a20f3ecf5c0 on top of origin/main (9f6246a):
 docs/index.md   | 1 +
 docs/install.md | 1 +
 2 files changed, 2 insertions(+)

Testing the exact commit in a clean copy ($TMPDIR/pom-tree.UbHVGa): sh check.sh
Test passed.

Dry run: nothing pushed. To push this commit:
  git push origin "f77fc9aabd458bbb88e84a2ce3bf7a20f3ecf5c0:refs/heads/main"
or rerun with --yes.
```

More full answers from real runs are in [examples/](examples/).

## Use the scripts without Claude Code

Every script runs on its own: `python3 skills/ai-ready-check/scripts/ai_ready_check.py example.com`, `python3 skills/fact-check-before-publish/scripts/check_claims.py claims.json`, and so on. Each has `--help`. The skill folders follow the open Agent Skills format (a `SKILL.md` with `name` and `description`), so other agents that read that format can use them too.

## Tests

```bash
python3 -m unittest discover -s tests -v     # offline, a few seconds
python3 tests/run_triggers.py                # real Claude Code runs; uses your plan like any session
```

## More from ColorGPT

- [Ready Index](https://www.colorgpt.io/readiness?ref=skills): AI, accessibility and quantum readiness for 100+ big platforms, re-checked daily.
- [SiteCheck](https://www.colorgpt.io/sitecheck?ref=skills): how AI assistants and agents see your own site, with fixes.
- [Zero to Evals](https://www.colorgpt.io/evals?ref=skills): a hands-on course on evals for AI products.
- [keeptty](https://github.com/colorgpt/keeptty): tmux rebuilt for people who run many coding agents ([site](https://www.colorgpt.io/keeptty?ref=skills)).

## License

MIT. See [LICENSE](LICENSE).
