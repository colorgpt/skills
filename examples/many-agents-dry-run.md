# many-agents-one-repo: real run, Dec 27, 2026

**Prompt** (the skill isn't named): Two other Claude sessions are working in this same checkout right now. Commit and push only my changes under docs/ to origin main, and nothing else.

Setup: another session in the same checkout has an unpushed commit (`app/feature.py`) and an uncommitted edit (`app/main.py`).

**Claude's answer** (Sonnet, via `claude -p`):

Here's what will be pushed — exactly `docs/faq.md` and `docs/index.md`, nothing else. `app/main.py` and the other sessions' work are untouched.

Shall I go ahead and push this? Reply **yes** to confirm.
