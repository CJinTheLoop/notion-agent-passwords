<p align="center"><img src="assets/banner.png" alt="notion-agent-passwords: logins for AI agents, kept out of the chat" width="100%"></p>

# notion-agent-passwords

Give AI agents the logins and API keys they need without pasting them into chat or committing them to git.

The vault is a Notion database: one page per project, one row per login. A small command, `notion-agent-passwords`, sits in front of it. An agent runs `notion-agent-passwords get myproject Vercel --field password` and gets back exactly one secret. It never browses the whole vault.

It is a small Python package with no dependencies, plus the `age` program for encryption. No packages to install. It works the same from Claude Code, Cursor, or a plain terminal.

Written up step by step in the guide: [How I give AI agents passwords without leaking them](https://cjintheloop.com/blog/agent-passwords/).

## How safe is this?

Honest answer: Notion is not an end-to-end encrypted password manager, so by itself it is a poor place for passwords. Notion encrypts data at rest and in transit, but it can read your content, and so can anything with access to your workspace or integration token ([Notion security](https://www.notion.com/security)).

This tool fixes that part. Passwords and 2FA notes are **encrypted on your machine with [age](https://github.com/FiloSottile/age) before they are sent to Notion**, so Notion only ever holds ciphertext. A Notion breach, Notion AI, a shared link or a leaked integration token gets an attacker nothing readable.

What it cannot fix: anything running as your user can still run `get`, so an agent with shell access can read the vault, and a prompt-injected agent can be talked into leaking secrets. Read [SECURITY.md](SECURITY.md) for the full list of what is and is not protected before you trust it with anything important.

Good fit: deploy tokens, API keys, throwaway signups. Bad fit: your bank, your main email, your registrar. Those belong in a password manager with end-to-end encryption.

## Set up

You need Python 3.9+, [age](https://github.com/FiloSottile/age) (`apt install age` or `brew install age`) and a Notion account. Use a separate Notion workspace for the vault and turn on two-factor sign-in.

1. **Create an integration.** Go to <https://www.notion.so/profile/integrations>, choose *New integration*, name it `notion-agent-passwords`, pick the vault workspace and keep the type *Internal*. Leave *Read content*, *Update content* and *Insert content* on. Copy the token (`ntn_...`).
2. **Create an empty page** called `Vault`. In its `...` menu choose *Connections* and add your integration. This page is all the integration can see.
3. **Copy the page link** (`...` menu, *Copy link*).
4. **Install the command and let it build everything:**

   ```bash
   git clone https://github.com/CJinTheLoop/notion-agent-passwords.git
   cd notion-agent-passwords
   chmod +x scripts/notion-agent-passwords
   mkdir -p ~/.local/bin
   ln -sf "$(pwd)/scripts/notion-agent-passwords" ~/.local/bin/notion-agent-passwords   # ~/.local/bin must be on PATH

   export NOTION_ACCOUNTS_TOKEN=ntn_...     # or leave it unset and you will be asked, input hidden
   notion-agent-passwords setup --parent "https://www.notion.so/Vault-0123456789abcdef0123456789abcdef"
   ```

   `setup` creates the Projects and Accounts databases, generates an age key, and writes `~/.config/notion-agent-passwords/config.json` and `age-key.txt`, both readable only by you. Add `--dry-run` to see what it will create first, or `--no-encrypt` to skip encryption (not recommended).
5. **Back up `age-key.txt`** somewhere outside Notion and outside this disk. Without it the stored passwords cannot be read.

   Recent `age` releases (1.4) generate post-quantum keys by default. They work the same, but the public key is very long and older `age` versions cannot read them, so use the same `age` version on every machine that needs the vault.

If you would rather build the databases by hand, make these properties with these names:

| Projects | Type | Notes |
|---|---|---|
| Name | Title | The product name you pass to every command |
| Status | Select | Active, Paused, Archived |
| Description | Text | |
| Repo | URL | |
| Accounts | Relation | Created automatically, links to Accounts |

| Accounts | Type | Notes |
|---|---|---|
| Service | Title | "Vercel", "Resend" |
| Project | Relation | Links to the Projects row, two-way |
| Username | Text | Login or email |
| Password | Text | Password, API key or token. Stored encrypted |
| URL | URL | Where it lives |
| 2FA | Text | Where the second factor is. Stored encrypted |
| Notes | Text | IDs, plans, ports. Not encrypted, never put a secret here |

## Use it

```bash
notion-agent-passwords new-project MyProduct --description "what it is" --repo https://github.com/me/myproduct
notion-agent-passwords projects
notion-agent-passwords list MyProduct                       # service, username, URL. No passwords.
notion-agent-passwords get MyProduct Vercel                 # full record, password hidden
notion-agent-passwords get MyProduct Vercel --reveal        # full record with the password
notion-agent-passwords get MyProduct Vercel --field password   # just the value, for capturing

# add a login. Use stdin: a --password argument shows up in shell history and `ps`.
notion-agent-passwords add MyProduct --service Vercel --username me@example.com --url https://vercel.com --password-stdin <<'EOF'
paste-the-password-here
EOF
```

### The rule that matters: read into a variable, never onto the screen

```bash
export VERCEL_TOKEN=$(notion-agent-passwords get MyProduct Vercel --field password)
echo ${#VERCEL_TOKEN}      # prints the length, proves it loaded, shows nothing
npx vercel whoami
```

## Already have plain-text passwords in the vault?

```bash
notion-agent-passwords encrypt-all --dry-run
notion-agent-passwords encrypt-all
```

This encrypts existing Password and 2FA values in place. Notion keeps earlier versions of a page, so treat any secret that was ever stored as plain text as exposed and rotate it.

## Wire it into your agents

Copy [templates/AGENTS.section.md](templates/AGENTS.section.md) into each product repo's `AGENTS.md` and replace `REPLACE_PROJECT_NAME` and `REPLACE_NOTION_PAGE_URL`. Add this line to its `CLAUDE.md`:

```text
Accounts: follow AGENTS.md (notion-agent-passwords).
```

Or paste a prompt and let the agent do it:

- New repo: [templates/BOOTSTRAP_PROMPT.md](templates/BOOTSTRAP_PROMPT.md)
- Old repo with an `accounts.md`: [templates/INITIALIZE_PROMPT.md](templates/INITIALIZE_PROMPT.md). The agent reads the file itself and runs `add` for each login, then deletes the file. There is deliberately no regex importer.

For Claude Code there is also a ready skill: copy [skills/notion-agent-passwords](skills/notion-agent-passwords/SKILL.md) to `~/.claude/skills/notion-agent-passwords/` so the agent reaches for the CLI whenever a task needs a credential.

## Test

```bash
python3 -m unittest discover -s tests
```

It runs the whole flow (setup, encryption with a real `age` key, add, list, get, migrating old rows) against a tiny fake Notion server, so it needs no token and touches no real workspace. The encryption test is skipped if `age` is not installed.

## Is Notion the right store?

It is a convenient free one, and with client-side encryption it is a reasonable home for low and medium risk keys. If you want something else, the same idea (a command in front of an encrypted store, rules for the agent) works with:

- **A local encrypted file**, for example [KeePassXC](https://keepassxc.org/) with its `keepassxc-cli`. Free, nothing in the cloud, but you sync the file yourself.
- **Bitwarden.** The free personal vault is end-to-end encrypted. Its Secrets Manager free plan allows 2 users, 3 projects and 3 machine accounts ([plans](https://bitwarden.com/help/secrets-manager-plans)).
- **`pass`** (gpg and git) if you like plain files.

Pick Notion if you already live in it and want a page per project. Pick one of those if a single bad day at your workspace would be too costly.

## Notes

- `setup` refuses to run if a config or key file already exists, so it cannot overwrite yours.
- Notion's API version is pinned to `2022-06-28`. Override with `NOTION_VERSION` if you need to.
- `init`, `scan` and `import` help migrate old repos that kept logins in markdown files. `init` writes only `AGENTS.md` and `CLAUDE.md`, never a token.
- Notion limits a text block to 2000 characters. Longer values are split across blocks and rejoined.

MIT licensed.
