# terms-check: real run, Dec 27, 2026

**Prompt** (the skill isn't named): What do GitHub's terms of service say about scraping, and about using content to train AI? https://docs.github.com/en/site-policy/github-terms/github-terms-of-service

**Claude's answer** (Sonnet, via `claude -p`):

All 9 quotes verified. Here is the full report.

---

## GitHub Terms of Service — Scraping & AI Training

**Reading perspective: a third party considering scraping GitHub content or using it to train AI models.**
**Source:** https://docs.github.com/en/site-policy/github-terms/github-terms-of-service
**Effective date shown on page:** April 27, 2026 | **Date read:** 2026-12-27

---

### Findings

| # | Topic | Mark | Quote (verified word-for-word) | Section |
|---|---|---|---|---|
| 1 | **GitHub training on your public content** | **restricts** (you) / permits (GitHub) | "You grant GitHub and our Affiliates the right to … develop, and improve the Service, including by training AI Features, and for the purpose of training, developing, and improving artificial intelligence and machine learning models and technologies of our Affiliates." | D.4 — License Grant to Us |
| 2 | **GitHub training — clarification** | **neutral** | "use of Your Content to develop, train, and improve artificial intelligence and machine learning models … is within the scope of this license and does not constitute a sale or other restricted transfer of Your Content." | D.4 |
| 3 | **Third-party access to public repos** | **permits** (with conditions) | "Unless specifically set forth herein, these Terms do not restrict lawful access to or use of the contents of public repositories by third parties, or by GitHub or its Affiliates." | D.8 — Public Repositories and Lawful Access |
| 4 | **Scraping public content for commercial AI** | **restricts** | "By using automated means to access, collect, or otherwise use ('Access') any publicly accessible Content from the Service for the purpose of developing or training any commercially available artificial intelligence model, machine learning system, or similar technology…" [you waive reciprocal access restrictions on your own platform and must not block GitHub's counter-access] | D.9 — Access Reciprocity |
| 5 | **Carve-outs from D.9** | **permits** | "This Section D.9 does not apply to Access solely for the purpose of academic research or if, on the date you Access the Content, the number of monthly active users of the products or services made available by you is less than 700 million in the preceding calendar month." | D.9 |
| 6 | **Private repo content fed into AI Features** | **restricts** (conditional) | "If you provide your private repository content as Input to AI Features, we may use that Input to provide, develop, train, and improve the Service, including AI Features." | E.3 — Access |
| 7 | **Copilot/AI Feature inputs & outputs — opt-out available** | **restricts** (with opt-out) | "You also grant GitHub and its Affiliates a license to collect and use your Inputs and Outputs to develop, train and improve … unless (a) you opt out through your account settings, or (b) your use of the Service is governed by a GitHub Customer Agreement or volume licensing agreement." | J.3 — Development and Improvement |
| 8 | **No sharing with third-party AI providers** | **permits** (protects you) | "This license does not, however, permit GitHub or its Affiliates to share your Inputs or Outputs with third-party AI model providers for their own independent model training purposes." | J.3 |
| 9 | **API — no scraping for spam/data sales** | **restricts** | "You may not use the API to download data or Content from GitHub for spamming purposes, including for the purposes of selling GitHub users' personal information, such as to recruiters, headhunters, and job boards." | H — API Terms |

---

### What it adds up to

**On scraping:** The terms do not flatly ban scraping public repositories — D.8 expressly says they don't restrict "lawful access" to public repos by third parties. However, D.9 introduces a significant catch for anyone training a **commercial AI model**: if you scrape GitHub's public content for that purpose using automated means, you must not block GitHub from reciprocally crawling your own publicly accessible data, and you cannot use technical measures to retaliate against GitHub doing so. The carve-out in D.9 is very narrow — only academic research or companies with under 700 million monthly active users are exempt (which covers almost everyone except other big-tech platforms like Google or Meta).

**On AI training with your own content:** GitHub grants itself a broad license in D.4 to use anything you post publicly to train its own AI models — there is no opt-out for this. For **Copilot inputs and outputs** specifically (Section J.3), there is an opt-out in account settings, and GitHub commits not to share those with third-party AI providers. But the J.3 opt-out explicitly does **not** apply to content in public repositories (D.4–D.8 still govern that).

**Private repos:** GitHub treats private repository content as confidential and won't use it for AI training unless you actively feed it into an AI Feature yourself.

**Gaps / topics found nothing on:** explicit rate-limit rules for scraping (the API section mentions suspension for abuse but no numeric limits in the ToS itself — those are in the separate API documentation); the terms don't address robots.txt compliance directly.

---

*This is a reading of the text, not legal advice.*
