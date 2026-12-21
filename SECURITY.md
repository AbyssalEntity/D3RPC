# Security policy

Use the newest D3RPC release. Report security problems in private, not in a public
issue. Never put secrets in an issue, log, or screenshot.

## Supported versions

Use the newest D3RPC release. Older releases do not get security fixes.

## Report a vulnerability

Do not open a public issue for a security problem.

Use GitHub's private vulnerability reporting:

1. Open the repository on GitHub.
2. Open **Security**.
3. Open **Advisories**.
4. Choose **Report a vulnerability**.

Include the affected file or release, the steps to reproduce it, and the impact.
Remove your bot token, `sheet_key`, and any other secret from logs and screenshots.

We aim to answer within 7 days. We will confirm the report, ask for missing
details, and agree on a fix and disclosure time with you.

## Secrets

Do not put `bot.txt`, `DISCORD_TOKEN`, `BOARD_SHEET_KEY`, or `sheet_key` in a
commit, issue, log, or screenshot. The repository enables secret scanning and
push protection. If a secret is committed, rotate it first, then remove it from
the repository history.
