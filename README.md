<p align="center"><img src="assets/banner.png" alt="agent-passwords: logins for AI agents, kept out of the chat" width="100%"></p>

# agent-passwords

Give AI agents the logins and API keys they need without pasting them into chat or committing them to git.

The vault is a Notion database: one page per project, one row per login. A small command, `agent-passwords`, sits in front of it. An agent runs `agent-passwords get myproject Vercel --field password` and gets back exactly one secret. It never browses the whole vault.

It is one Python file with no dependencies. No packages to install. It works the same from Claude Code, Cursor, or a plain terminal.

Written up step by step in the guide: [How I give AI agents passwords without leaking them](https://cjintheloop.com/blog/agent-passwords/).

## Read this first: what Notion is and is not

Notion is not a zero-knowledge password manager. Anyone with access to your workspace, or to the integration token, can read the passwords in plain text, and Notion staff can technically access workspace data. What you get here is convenience, one place to look, and good habits for agents. If you need end-to-end encryption, use a real password manager and keep this for low-to-medium risk keys (deploy tokens, API keys, throwaway signups).

To keep it as safe as it can be:

- Use a **separate Notion workspace** for the vault, not the one your team or clients share.
- Turn on two-factor sign-in for that Notion account.
- Share **only the vault page** with the integration. Never give it the whole workspace.
- One token per product. If one leaks you revoke one token, and nothing else breaks.
- Treat any secret that has ever appeared in a chat transcript as leaked, and rotate it.

## Set up Notion (5 minutes)

1. **Create an integration.** Go to <https://www.notion.so/profile/integrations>, choose *New integration*, name it `agent-passwords`, pick your vault workspace, and keep the type *Internal*. Under capabilities leave *Read content*, *Update content* and *Insert content* on. Copy the token (`ntn_...`).
2. **Create an empty page** called `Vault` (or anything). Open it, click the `...` menu, then *Connections*, and add your `agent-passwords` integration. This is the only thing the integration can see.
3. **Copy the page link** (`...` menu, *Copy link*).
4. **Let the tool build the databases.** It creates a *Projects* database and an *Accounts* database, links them, and writes your config:

   ```bash
   export NOTION_ACCOUNTS_TOKEN=ntn_...      # or leave it unset and you'll be asked, input hidden
   agent-passwords setup --parent "https://www.notion.so/Vault-0123456789abcdef0123456789abcdef"
   ```

   Use `--dry-run` first to see exactly what will be created.

The databases look like this. If you would rather build them by hand, make the same properties with the same names:

| Projects | Type | Notes |
|---|---|---|
| Name | Title | The product name you pass to every command |
| Status | Select | Active, Paused, Archived |
| Description | Text | |
| Repo | URL | |
| Accounts | Relation | Created automatically, links to Accounts |

| Accounts | Type | Notes |
|---|---|---|
| Service | Title | "Vercel", "Resend", "Google Analytics" |
| Project | Relation | Links to the Projects row, two-way |
| Username | Text | Login or email |
| Password | Text | Password, API key or token |
| URL | URL | Where it lives |
| 2FA | Text | Where the second factor is, never the seed unless you accept that risk |
| Notes | Text | IDs, plans, ports |

## Install the command

```bash
git clone https://github.com/CJinTheLoop/agent-passwords.git
cd agent-passwords
chmod +x scripts/agent-passwords
mkdir -p ~/.local/bin
ln -sf "$(pwd)/scripts/agent-passwords" ~/.local/bin/agent-passwords   # make sure ~/.local/bin is on PATH
agent-passwords projects
```

`setup` writes `~/.config/agent-passwords/config.json` with mode 600. You can also keep the three values in a gitignored `.env` in a product repo (`NOTION_ACCOUNTS_TOKEN`, `NOTION_PROJECTS_DB`, `NOTION_ACCOUNTS_DB`, see [templates/env.example](templates/env.example)). The `.env` is read first, then the config file. Never commit either.

## Use it

```bash
agent-passwords new-project MyProduct --description "what it is" --repo https://github.com/me/myproduct
agent-passwords projects
agent-passwords list MyProduct                       # service, username, URL. No passwords.
agent-passwords get MyProduct Vercel                 # full record, includes the password
agent-passwords get MyProduct Vercel --field password   # just the value, for capturing

# add a login. Prefer stdin: a --password argument shows up in shell history and `ps`.
printf '%s\n' "$PASS" | agent-passwords add MyProduct --service Vercel --username me@example.com --url https://vercel.com --password-stdin
```

### The rule that matters: read into a variable, never onto the screen

```bash
export VERCEL_TOKEN=$(agent-passwords get MyProduct Vercel --field password)
echo ${#VERCEL_TOKEN}      # prints the length, proves it loaded, shows nothing
npx vercel whoami
```

## Wire it into your agents

Copy [templates/AGENTS.section.md](templates/AGENTS.section.md) into each product repo's `AGENTS.md` and replace `REPLACE_PROJECT_NAME`, `REPLACE_NOTION_PAGE_URL` and `REPLACE_NOTION_HUB_URL`. Add this line to its `CLAUDE.md`:

```text
Accounts: follow AGENTS.md (agent-passwords).
```

Or paste a prompt and let the agent do it:

- New repo: [templates/BOOTSTRAP_PROMPT.md](templates/BOOTSTRAP_PROMPT.md)
- Old repo with an `accounts.md`: [templates/INITIALIZE_PROMPT.md](templates/INITIALIZE_PROMPT.md). The agent reads the file itself and runs `add` for each login, then deletes the file. There is deliberately no regex importer.

For Claude Code there is also a ready skill: copy [skills/agent-passwords](skills/agent-passwords/SKILL.md) to `~/.claude/skills/agent-passwords/` so the agent reaches for the CLI whenever a task needs a credential.

## Test

```bash
python3 -m unittest discover -s tests
```

It runs the whole flow (setup, add, list, get) against a tiny fake Notion server, so it needs no token and touches no real workspace.

## Notes

- `setup` refuses to run if a config file already exists, so it cannot overwrite yours.
- Notion's API version is pinned to `2022-06-28`. Override with `NOTION_VERSION` if you need to.
- `init`, `scan` and `import` help migrate old repos that kept logins in markdown files.

MIT licensed.
