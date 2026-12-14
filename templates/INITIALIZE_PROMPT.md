# Initialize prompt (old product repos)

Paste everything below the line into Cursor or Claude Code **in the product repo root**.

Use this on existing projects that already have `accounts.md` / `ACCOUNTS.md` (or similar). For a brand-new empty repo, [BOOTSTRAP_PROMPT.md](BOOTSTRAP_PROMPT.md) is enough.

---

Initialize agent-passwords for this old project.

Goal: Notion project exists, `AGENTS.md` / `.env` / `CLAUDE.md` are set up, and **you** (the agent) import every login from local account markdown into Notion with `agent-passwords add`. Do not use regex parsers.

Do this, in order:

1. Confirm `agent-passwords` is on PATH. If not, tell me to symlink `agent-passwords/scripts/agent-passwords` to `~/.local/bin`. Do not invent a second password store.

2. From the **git repo root** list local account files (paths only, no passwords):

   `agent-passwords scan`

3. Initialize Notion + agent files (does **not** parse or delete `accounts.md`):

   `agent-passwords init`

   Optional flags if the folder name is wrong or you know the GitHub URL:

   `agent-passwords init --name ProjectName --repo https://github.com/org/repo --description "one line"`

4. That command will:
   - Create the Notion project row if it does not exist
   - Write gitignored `.env` with Notion keys and page/hub URLs (do not print the token)
   - Add empty keys to `.env.example` and ensure `.env` is gitignored
   - Insert/refresh the Project accounts section in `AGENTS.md` (keep other rules)
   - Add `Accounts: follow AGENTS.md (agent-passwords).` to `CLAUDE.md`
   - Print any `accounts.md` paths found and `import agent_required`

5. **AI import (required):** Read each listed file yourself. For every distinct login, mailbox, API key, or token, run:

   `agent-passwords add ProjectName --service NAME --username USER --password 'PASS' --url URL --notes TEXT`

   - Put API keys/tokens in `--password` when there is no separate password.
   - Skip note-only sections (DNS, TODOs) unless they contain a usable secret.
   - Re-running `add` for a new service name is fine; check `list` first to avoid obvious duplicates.

6. Confirm with `agent-passwords list ProjectName` (no passwords). Count should match what you imported.

7. Delete local `accounts.md` / `ACCOUNTS.md` only after a successful import. Notion is the store. Do not recreate them.

8. Do not commit `.env`. Do not paste passwords, PATs, or API keys into chat, git, or wiki.

9. Reply with: project name, Notion page URL, files touched, how many accounts added. No secret values.
