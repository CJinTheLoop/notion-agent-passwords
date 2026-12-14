# Bootstrap prompt (paste into Cursor or Claude Code in a product repo)

Copy everything below the line into a new chat in the product repo.

---

Set up Notion-backed project accounts for this repo using agent-passwords.

Do this:

1. **Project name.** Use the git repo name (folder name if that matches). Call it PROJECT.

2. **`.env` (gitignored, real secrets).** Ensure `.env` is in `.gitignore`. Create or update the repo-root `.env` with:

   ```
   NOTION_ACCOUNTS_TOKEN=
   NOTION_PROJECTS_DB=
   NOTION_ACCOUNTS_DB=
   NOTION_PROJECT_PAGE_URL=
   NOTION_PROJECTS_HUB_URL=
   ```

   Fill them from, in order: values I paste in this chat, else `~/.config/agent-passwords/config.json` (`token` → `NOTION_ACCOUNTS_TOKEN`, `projects_db` → `NOTION_PROJECTS_DB`, `accounts_db` → `NOTION_ACCOUNTS_DB`). Do not print the token in your reply. Do not commit `.env`.

3. **`.env.example` (committed, empty values).** Add the same keys with empty values. No PAT.

4. **Notion project row.** If `agent-passwords` is on PATH, run `agent-passwords projects`. If PROJECT is missing: `agent-passwords new-project PROJECT --description "…" --repo <github url if known>`. Put the new page URL in `NOTION_PROJECT_PAGE_URL`. Hub URL goes in `NOTION_PROJECTS_HUB_URL` (the Projects hub page, not the database id).

5. **`AGENTS.md`.** If the file exists, keep other rules and insert this section near the top. If it does not exist, create it. Replace placeholders with PROJECT and the Notion URLs from `.env` (URLs only, never the PAT):

```markdown
## Project accounts (Notion)

Source of truth for logins, API keys, 2FA notes, and mailboxes is Notion (Projects + Accounts databases). Do not store secrets in markdown, git, wiki, or commit messages.

**This project:** `PROJECT`
**Notion page:** NOTION_PROJECT_PAGE_URL
**Hub:** NOTION_PROJECTS_HUB_URL
**CLI:** [agent-passwords](https://github.com/CJinTheLoop/agent-passwords) (`agent-passwords` on PATH)

Credentials for the CLI are in this repo’s `.env`: `NOTION_ACCOUNTS_TOKEN`, `NOTION_PROJECTS_DB`, `NOTION_ACCOUNTS_DB`. Never commit `.env`.

### When to use

- User asks for a password, API key, or login, or you need one to finish a task: `get`
- User pastes a new account: `add` (do not write `accounts.md`)
- Local `accounts.md` still exists: read it yourself and `add` each login (AI, not regex). See AGENTS.md in agent-passwords templates.
- New product in Notion: `new-project`
- Check what already exists: `list`

### Commands (Cursor and Claude Code)

If `agent-passwords` is not on PATH, tell the user to symlink `scripts/agent-passwords` from agent-passwords to `~/.local/bin`. Do not invent a second password store.

```bash
agent-passwords projects
agent-passwords list PROJECT
agent-passwords get PROJECT <Service>
agent-passwords add PROJECT \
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
- `get` prints the password. Use it to log in or fill other `.env` app keys. Do not echo it into PRs, wiki, or chat dumps.
- Prefer copying the full section from `templates/AGENTS.section.md` in agent-passwords so the AI import rules stay in sync.

### Rules

1. Infer the project name from this file (`PROJECT`), not from folder names that might differ.
2. App runtime secrets also go in `.env` (gitignored).
3. Same CLI on Cursor and Claude Code. `CLAUDE.md` must contain: `Accounts: follow AGENTS.md (agent-passwords).`
```

6. **`CLAUDE.md`.** Create or append: `Accounts: follow AGENTS.md (agent-passwords).`

7. **Reply** with: project name, Notion page URL, that `.env` was written (no secret values), and that `AGENTS.md` is ready. Then run `agent-passwords list PROJECT` to confirm.
