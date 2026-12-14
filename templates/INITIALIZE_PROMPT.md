# Initialize prompt (old product repos)

Paste everything below the line into Claude Code or Cursor in the product repo root. Use it on an existing project that keeps logins in `accounts.md` or similar. It assumes `notion-agent-passwords` is installed and set up (see the README).

---

Move this project's logins into the notion-agent-passwords vault.

1. Run `notion-agent-passwords scan` to list local account files (paths only).
2. Run `notion-agent-passwords init`. It creates the Notion project row if needed and writes `AGENTS.md` and `CLAUDE.md`. It does not write any token or secret into this repo, and it does not read your account files.
3. Read each listed file yourself. For every distinct login, mailbox, API key or token, run:
   ```
   notion-agent-passwords add PROJECT --service NAME --username USER --url URL --notes TEXT --password-stdin <<'EOF'
   the-password-exactly-as-written
   EOF
   ```
   Use the quoted `'EOF'` heredoc exactly like this. Do not put the password in double quotes or in an argument: characters like `$`, backticks and `!` would be expanded or corrupted, and a value taken from an untrusted file could run a command.
   Put API keys in the password field when there is no separate password. Skip sections that are only notes, like DNS or TODOs, unless they hold a usable secret.
4. Run `notion-agent-passwords list PROJECT` and check the count matches what you imported.
5. Every secret you read in step 3 is now in this chat transcript. Say so in your reply and tell me to rotate anything important afterwards. Then delete the local account files only after the import is confirmed. Do not recreate them. Make sure they are not in git history; if they are, tell me so I can rotate those secrets.
6. Never print passwords, tokens or keys in chat, commits or docs.
7. Reply with the project name, the Notion page URL, the files you changed and how many accounts you added. No secret values.
