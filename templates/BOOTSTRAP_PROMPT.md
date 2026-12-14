# Bootstrap prompt (paste into Claude Code or Cursor in a product repo)

Copy everything below the line into a new chat in the product repo. It assumes `notion-agent-passwords` is already installed and set up on this machine (see the README).

---

Wire this repo up to the notion-agent-passwords vault.

1. **Project name.** Use the git repo name. Call it PROJECT.
2. **Notion project row.** Run `notion-agent-passwords projects`. If PROJECT is missing, run `notion-agent-passwords new-project PROJECT --description "<one line>" --repo <github url if known>`.
3. **AGENTS.md.** Copy the section from `templates/AGENTS.section.md` in the notion-agent-passwords repo (https://github.com/CJinTheLoop/notion-agent-passwords) into this repo's `AGENTS.md`, near the top, keeping any existing rules. Replace `REPLACE_PROJECT_NAME` with PROJECT and `REPLACE_NOTION_PAGE_URL` with the project's Notion page URL from the `projects` output.
4. **CLAUDE.md.** Create or append this line: `Accounts: follow AGENTS.md (notion-agent-passwords).`
5. **No secrets in the repo.** Do not create a `.env` with the Notion token. The CLI reads its own config from `~/.config/notion-agent-passwords/`.
6. Reply with the project name, the Notion page URL and the files you changed. Do not print any secret values.
