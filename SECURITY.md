# Security model

This tool puts a Notion database behind a small command so AI agents can fetch one secret at a time. This page says plainly what that does and does not protect.

## What it protects

Passwords and 2FA notes are encrypted on your machine with [age](https://github.com/FiloSottile/age) before they are sent to Notion. Notion only stores ciphertext for those fields. So these all end up harmless:

- a Notion breach, or anyone at Notion reading your workspace data
- Notion AI, search or integrations that read your pages
- a shared page link, a workspace export or a page-history restore
- a leaked integration token: it can read the database, but it holds no key to decrypt anything

It also keeps secrets out of chat transcripts and git when the agent follows the rules in `templates/AGENTS.section.md`: capture with `--field password` into a variable, pass new passwords on stdin from a quoted heredoc, never print a value. Importing an old `accounts.md` is the exception: the agent has to read the file, so every secret in it passes through that transcript. Rotate anything important after an import.

## What it does not protect

- **A compromised machine.** The age key and the Notion token both live on your disk (mode 600). Anything running as your user can run `get`, including an agent that has shell access. An agent you let run commands can read every secret in the vault. Give each agent only the vault it needs, and prefer one vault per risk level.
- **Prompt injection.** A web page or a file an agent reads can tell it to dump secrets. Encryption does not help here, because the agent is allowed to decrypt. Do not give an agent that browses untrusted pages access to high-value secrets.
- **Tampering.** age encrypts but does not prove who wrote a value. Anyone holding a write-capable Notion token can replace a stored password with ciphertext of their own (the public key is not secret), and your agent would use it. A leaked token cannot read your secrets, but it can swap them. The CLI warns about values stored as plain text while encryption is on, and refuses to write plain text unless the config says `"encrypt": false`. If tampering matters to you, keep the integration read-only after setup, or watch the page history.
- **Environment variables.** `NOTION_ACCOUNTS_TOKEN`, the database ids, `NOTION_AGENT_PASSWORDS_AGE_RECIPIENT` and `PATH` (which finds `age`) are trusted. Do not let a `.envrc` or direnv file from a cloned repo set them.
- **Plain-text fields.** Service names, usernames, URLs and notes are not encrypted. Never put a secret in Notes.
- **History from before you turned encryption on.** Notion keeps earlier versions of a page. `encrypt-all` encrypts what is there now, but old versions may still hold plain text. Rotate any secret that was ever stored unencrypted.
- **Losing the key.** If you lose `age-key.txt`, the stored passwords cannot be recovered. Back it up somewhere outside Notion and outside the same disk.
- **A key with no passphrase.** The key file is not passphrase-protected, because an agent needs to run unattended. If you only use this by hand you can protect the key with a passphrase: `age -p -o age-key.txt.enc age-key.txt`, then use the encrypted file as `age_identity` and delete the plain one. You will be prompted on each use.

## Choices made on purpose

- Nothing is read from a repo's `.env`, and `init` never writes the token into a repo. A cloned repo cannot redirect your secrets to someone else's workspace, and the token is not copied into every project.
- The Notion API address cannot be overridden except for `http://localhost` or `127.0.0.1` in tests (the host is parsed, so `http://127.0.0.1@evil.example` does not count), and redirects are never followed. The token is only sent to `api.notion.com`.
- Everything `setup` creates is private from the first byte (umask 077, directory mode 700, files 600), and the tool warns if the config, key or their directory are open to other users.
- Text that comes back from Notion is stripped of control characters before it is printed, so a planted entry cannot forge rows or inject terminal escapes.
- `get` hides the password unless you pass `--field password` or `--reveal`.
- `add --password-stdin` keeps passwords out of shell history and the process list. Requests use Python's `urllib`, not `curl`, for the same reason.
- `--otp-stdin` and `--password-stdin` keep secrets out of argv. The credentials in a git remote URL are never sent to Notion.
- No third-party packages. The only external program is `age`.

## Harden your setup

- Use a separate Notion workspace for the vault, with two-factor sign-in.
- Share only the vault page with the integration, and grant read, insert and update only.
- One token per product wherever a service allows it, so a leak costs one revoke.
- Keep high-value secrets (banking, your main email, a registrar login) in a real password manager with end-to-end encryption.
- Run `chmod 600` on the config and key files. The tool warns if they are readable by others.

## Reporting a problem

Open an issue on the repository. For something sensitive, say so in the issue title and leave the details out until we have talked.
