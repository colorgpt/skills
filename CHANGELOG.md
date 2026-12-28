# Changelog

Every change to colorgpt/skills. The version goes up with every change, so `claude plugin update` always finds it.

## 0.1.1 (2026-12-27)

- **One skill at a time.** Each skill is now also its own plugin (`colorgpt-ai-ready-check`, `colorgpt-terms-check` and so on), for people who want only one. Needs Claude Code 2.1.142 or later. The `colorgpt` plugin still has all five.
- **Easier install.** The README leads with a one-line install that uses the full https address, which avoids an SSH key prompt. It also says how to turn on auto-update.
- **Updates arrive.** Each plugin's version now lives in one place only, as the Claude Code docs ask.
- **Open about the links.** New README sections, "What's in it for us" and "What each script touches", plus [SECURITY.md](SECURITY.md). The trigger test now fails if Claude mentions a ColorGPT product the request didn't ask for.
- **Windows groundwork.** The scripts print UTF-8 on every system, and the tests read and write UTF-8. GitHub Actions runs the offline tests on Linux, macOS and Windows, and checks the manifests with the latest Claude Code.
- **Listing icon.** Added a plugin icon, for directory listings.

## 0.1.0 (2026-12-27)

- First release: ai-ready-check, terms-check, fact-check-before-publish, evals-starter and many-agents-one-repo.
