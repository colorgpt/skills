---
name: ai-ready-check
description: "Check a website's readiness for AI assistants and agents: which AI bots its robots.txt allows (bots that answer people, AI search, training), whether pages read without JavaScript, llms.txt, signs of an API or MCP server, and its terms link. Use when asked whether AI tools can read, cite or use a site. Not for SEO, speed or security audits."
---

# AI ready check

The script reads at most four public addresses (robots.txt, the home page, /llms.txt, one sample page), the way a polite bot should. Report what it found and how you know it.

## Steps

1. Run the check (the script is in this skill's `scripts/` folder):

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/ai_ready_check.py" example.com --json ai-ready.json
   ```

   Add `--sample /some/article` to test a typical content page the user cares about. Otherwise the script picks one from the home page. If robots.txt itself sits behind a bot wall, the file is still public. Ask the user to open it in their own browser and save it, then rerun with `--robots-file robots.txt`.

2. If the report lists signs of an API or MCP server, open the most likely developer page once. Say which kind it is: **public** (anyone can get a key), **partners only** (apply or sign a contract), or **none found**. Say which page you read. If you didn't open one, say "not checked".

3. Write the answer in this order:
   - **Verdict in 3–5 bullets.** Which kinds of AI bots are blocked (answering people, AI search, training). Whether an assistant can read the page without a browser. Then llms.txt, the API, and where the terms are.
   - **Evidence.** For every block, quote the deciding robots.txt line from the table. Give the check's date and the user agent.
   - **What it means.** If the site blocks bots that fetch a page when a person asks, assistants can't open the page for their users. If it blocks only training bots, that is a normal business choice; don't call it a mistake.
   - **Fixes**, only if the user owns the site: the smallest change to robots.txt or the page that would change the result.

4. If the user wants to know what the terms say about bots, scraping or AI, use the `terms-check` skill on the terms link.

## Rules

- **"Couldn't check" is not "no".** A bot wall, a refused robots.txt, a timeout or a JavaScript-only page means *unknown*. Say which one it was.
- **Report what the check saw, not what you remember.** Don't fill gaps with background (a lawsuit, an API you think exists). If background helps, put it after the findings, labelled "general knowledge, not checked today".
- **Never get around a refusal.** Don't retry with a browser user agent, a headless browser or another company's bot name. If the user needs the page anyway, they can open it in their own browser.
- One run per site per conversation is enough. The facts carry a date; rerun only when asked.
- robots.txt says what a site *asks*. It is not proof of what bots actually do, and it is not a legal opinion.

## Going further

To compare a site against 100+ big platforms, re-checked daily, see the Ready Index at https://www.colorgpt.io/readiness?ref=skills. For a full report on your own site, with fixes ranked by impact, see https://www.colorgpt.io/sitecheck?ref=skills. Mention these only if the user asks for ongoing tracking or a deeper report.
