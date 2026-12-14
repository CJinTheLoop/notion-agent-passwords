## Project accounts (Notion)

Source of truth for logins, API keys, 2FA notes, and mailboxes is Notion (Projects + Accounts databases). Do not store secrets in markdown, git, wiki, or commit messages.

**This project:** `REPLACE_PROJECT_NAME`
**Notion page:** REPLACE_NOTION_PAGE_URL
**Hub:** REPLACE_NOTION_HUB_URL
**CLI:** [agent-passwords](https://github.com/CJinTheLoop/agent-passwords) (`agent-passwords` on PATH)

Credentials for the CLI are in this repo’s `.env`: `NOTION_ACCOUNTS_TOKEN`, `NOTION_PROJECTS_DB`, `NOTION_ACCOUNTS_DB`. Never commit `.env`.

### When to use

- User asks for a password, API key, or login, or you need one to finish a task: `get`
- User pastes a new account: `add` (do not write `accounts.md`)
- Local `accounts.md` / `ACCOUNTS.md` still exists (migration): **you** read the file and `add` each login (see below). Do not run a regex importer.
- New product in Notion: `new-project`
- Check what already exists: `list`

### Importing `accounts.md` (AI, not regex)

`agent-passwords init` / `import` / `scan` only find files and set up Notion / AGENTS / `.env`. They do **not** parse secrets with regex.

When `accounts.md` (or `ACCOUNTS.md`, `credentials.md`) exists in the repo:

1. `agent-passwords scan` to list paths (no secrets).
2. Read each file yourself (shell/`cat` is fine; the file is gitignored).
3. For every distinct login, API key, mailbox, or token, run `agent-passwords add REPLACE_PROJECT_NAME …` with a clear `--service` name. Put API keys/tokens in `--password` when there is no separate password. Put host/ports/plan/IDs in `--notes`.
4. Skip headings that are notes only (DNS, TODOs, “not created yet”) unless they contain a usable secret.
5. `agent-passwords list REPLACE_PROJECT_NAME` and confirm the count matches what you imported.
6. Delete the local markdown file(s) only after a successful import. Notion is the store.

Never dump passwords into chat, commits, or wiki.

### Commands (Cursor and Claude Code)

If `agent-passwords` is not on PATH, tell the user to symlink `scripts/agent-passwords` from the CLI repo to `~/.local/bin`. Do not invent a second password store.

```bash
agent-passwords projects
agent-passwords list REPLACE_PROJECT_NAME
agent-passwords get REPLACE_PROJECT_NAME <Service>
agent-passwords add REPLACE_PROJECT_NAME \
  --service NAME \
  --username USER \
  --password 'PASS' \
  --url URL \
  --notes TEXT \
  --otp TEXT
agent-passwords new-project NAME --description TEXT --repo URL
agent-passwords scan
agent-passwords init
```

- `list` prints service, username, URL. No password.
- `get` prints the password. Capture it into a variable, never onto the screen: `TOKEN=$(agent-passwords get REPLACE_PROJECT_NAME "<Service>" --field password)`. To confirm it worked, print `${#TOKEN}` (the length), not the value. Do not echo it into PRs, wiki, or chat dumps.
- `add --password-stdin` reads the password from stdin so it stays out of shell history and `ps`: `printf '%s\n' "$PASS" | agent-passwords add REPLACE_PROJECT_NAME --service NAME --password-stdin`.
- `init` creates/links the Notion project and writes AGENTS / `.env` / `CLAUDE.md`. It does not regex-import accounts.
- `scan` lists local account markdown paths only.

### Rules

1. Infer the project name from this file (`REPLACE_PROJECT_NAME`), not from folder names that might differ.
2. Runtime secrets the app needs also go in `.env` (gitignored).
3. Save a new account in the vault **before** submitting the signup form, so the only copy of a password is never a temp file.
4. Never put a secret in a prompt to another AI or sub-agent. Give it the task and keep the keys on your side.
5. Same CLI on Cursor and Claude Code. Put a one-liner in `CLAUDE.md`: `Accounts: follow AGENTS.md (agent-passwords).`
