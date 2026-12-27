# Examples from real runs

Each file is real output, from a run on Dec 27, 2026. Nothing has been edited except local folder paths.

| File | What it shows |
|---|---|
| [ai-ready-check-nytimes.md](ai-ready-check-nytimes.md) | The script's report on nytimes.com: 387-line robots.txt, the deciding line for every AI bot, and a home page behind a bot wall, reported as "not checked" rather than guessed. |
| [fact-check-draft.md](fact-check-draft.md) | A short draft with four claims, and Claude's answer after the skill fired on "make sure the facts are right". |
| [terms-check-github.md](terms-check-github.md) | Claude's answer to "what do GitHub's terms say about scraping and AI training?", with every quote verified against the page. |
| [many-agents-dry-run.md](many-agents-dry-run.md) | Claude's answer to "push only my docs changes" in a checkout where another session has unpushed work. |
| [evals-starter-demo.txt](evals-starter-demo.txt) | The offline demo: three code checks, their agreement with labels, and a v1 → v2 comparison that catches a regression. |

The answers in the `.md` files come from `claude -p` runs by `tests/run_triggers.py` (model: Sonnet). The prompts don't name the skill.
