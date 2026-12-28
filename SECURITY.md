# Security

## What this pack does and doesn't do

- **No hooks.** Nothing runs when a session starts, and nothing runs in the background.
- **No pre-approved tools.** Claude Code asks you before each command a skill wants to run.
- **No telemetry.** The scripts never contact colorgpt.io or anyone else, except the addresses listed in the README's "What each script touches" table. Those are the site you name, your claim sources, and your git remote.
- **Polite fetching.** Web requests say who they are, obey robots.txt, wait between requests and stop at bot walls.
- **Nothing to install.** Standard-library Python and bash only, and every script can be read in a few minutes.

## Reporting a problem

Please report security problems privately through GitHub: https://github.com/colorgpt/skills/security/advisories/new

Examples of what to report:
- a script that contacts, writes or runs anything the README table doesn't list
- a way a fetched page or document can make a skill do something you didn't ask for
- anything that leaks a secret, a token or a local path

Ordinary bugs can go in a public issue.

We aim to reply within a week. We fix the latest version only, so update first (see the README's "Updates").
