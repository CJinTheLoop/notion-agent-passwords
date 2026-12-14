---
name: saas-passwords
description: >-
  Look up, add, or handle logins, passwords, API keys, tokens and 2FA notes for
  any project through the saas-passwords CLI (Notion is the store). Use whenever
  a task needs a credential, when the user pastes a new login, or before
  reading accounts.md or .env for a secret.
---

# saas-passwords

CLI: `saas-passwords` (see the repo README for install and config).

## Do this

1. Find the project name: the repo's `AGENTS.md` ("This project: `x`"), else `saas-passwords projects`.
2. See what exists: `saas-passwords list <project>` (never shows passwords).
3. Fetch a secret into a variable, never onto the screen:
   `TOKEN=$(saas-passwords get <project> "<Service>" --field password)`.
   To check it, print the length: `echo ${#TOKEN}`.
4. New login from the user: `printf '%s\n' "$PASS" | saas-passwords add <project> --service NAME --username U --url URL --notes TEXT --password-stdin`. Do not write `accounts.md`.
5. New product: `saas-passwords new-project NAME --description TEXT --repo URL`.

## Do not

- Echo `get` output, passwords or tokens into chat, commits, logs, PRs or docs.
- Put secrets in a prompt to another AI or sub-agent.
- Borrow another project's token. Ask first.
- Submit a signup form before the new password is saved in the vault.
