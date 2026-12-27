# fact-check-before-publish: real run, Dec 27, 2026

**Prompt** (the skill isn't named): I'm about to publish draft.md on my blog. Make sure the facts in it are right first.

**draft.md**:

```markdown
# Five Python facts for beginners

Python 3.13 was released on October 7, 2024 ([release page](https://www.python.org/downloads/release/python-3130/)).

PEP 8 says to use 4 spaces per indentation level ([PEP 8](https://peps.python.org/pep-0008/)).

PEP 8 limits lines to a maximum of 100 characters ([PEP 8](https://peps.python.org/pep-0008/)).

Python is the most popular programming language in the world.
```

**Claude's answer** (Sonnet, via `claude -p`):

Here are the results, checked 2026-12-27:

---

## Fact-check results: 2 of 4 claims confirmed

### Issues to fix before publishing

**c3 — WRONG NUMBER**
> *"PEP 8 limits lines to a maximum of **100** characters"*

The source says the opposite: **79 characters**, not 100. PEP 8 does mention that some teams agree on up to 99 characters for wider lines, but the stated maximum is 79.

**Fix:** Change `100` to `79`.

---

**c4 — NO SOURCE**
> *"Python is the most popular programming language in the world."*

No source is cited. This claim appears on many ranking sites (TIOBE, Stack Overflow Developer Survey, etc.), but they don't all agree and rankings change. Without a source, this can't be confirmed.

**Fix (pick one):**
- Add a citation (e.g., link to the TIOBE Index or Stack Overflow survey) and name the specific ranking/year.
- Soften to: *"Python consistently ranks among the top programming languages"* (still cite a source).
- Remove the sentence — it's not really a beginner Python fact anyway.

---

### Confirmed claims

| ID | Claim | Source |
|----|-------|--------|
| c1 | Python 3.13 released October 7, 2024 | python.org ✅ |
| c2 | PEP 8: 4 spaces per indentation level | peps.python.org ✅ |

---

Two fixes needed before this is ready to publish. The line-length number is a clear error that could mislead beginners — `79` is what PEP 8 actually says.
