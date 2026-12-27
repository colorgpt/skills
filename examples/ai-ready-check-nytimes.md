# AI readiness: https://www.nytimes.com
Checked 2026-12-27T20:40:50Z as `colorgpt-skills/1.0 (+https://github.com/colorgpt/skills)`.

**robots.txt**: found (387 lines) (via https://www.nytimes.com/robots.txt).
**AI crawler access: 33%** of points (bots that answer people 3, AI search and search engines 2, training 1; blocked only on content pages = half).

| Bot | Maker | Purpose | Home page | Sample page | Deciding rule |
|---|---|---|---|---|---|
| ChatGPT-User | OpenAI | fetches a page when a person asks | BLOCKED | - | line 178: Disallow: / |
| Claude-User | Anthropic | fetches a page when a person asks | BLOCKED | - | line 187: Disallow: / |
| Perplexity-User | Perplexity | fetches a page when a person asks | BLOCKED | - | line 283: Disallow: / |
| Meta-ExternalFetcher | Meta | fetches a page when a person asks | BLOCKED | - | line 251: Disallow: / |
| MistralAI-User | Mistral | fetches a page when a person asks | allowed | - | falls under * |
| OAI-SearchBot | OpenAI | AI search index | BLOCKED | - | line 267: Disallow: / |
| Claude-SearchBot | Anthropic | AI search index | BLOCKED | - | line 184: Disallow: / |
| PerplexityBot | Perplexity | AI search index | BLOCKED | - | line 280: Disallow: / |
| Amazonbot | Amazon | AI search index | allowed | - | named, no rule matched |
| Applebot | Apple | AI search index | allowed | - | falls under * |
| DuckAssistBot | DuckDuckGo | AI search index | BLOCKED | - | line 205: Disallow: / |
| GPTBot | OpenAI | AI training | BLOCKED | - | line 234: Disallow: / |
| ClaudeBot | Anthropic | AI training | BLOCKED | - | line 181: Disallow: / |
| Google-Extended | Google | AI training | BLOCKED | - | line 231: Disallow: / |
| Applebot-Extended | Apple | AI training | BLOCKED | - | line 153: Disallow: / |
| Meta-ExternalAgent | Meta | AI training | BLOCKED | - | line 247: Disallow: / |
| CCBot | Common Crawl | AI training | BLOCKED | - | line 175: Disallow: / |
| Googlebot | Google | search engine (feeds AI answers) | allowed | - | named, no rule matched |
| Bingbot | Microsoft | search engine (feeds AI answers) | allowed | - | falls under * |
| * | any bot not named | rules for unnamed bots | allowed | - | no rule matched |

**Home page**: not checked (DataDome CAPTCHA)
**llms.txt**: not checked (DataDome CAPTCHA)
**Terms link**: not checked (home page not read)
**Signs of an API or MCP**: not checked (home page not read).

Requests made: 3.
