# Agent Rules

This repo is **notion-agent-passwords**, the CLI. Product repos copy [templates/AGENTS.section.md](templates/AGENTS.section.md) into their own `AGENTS.md`.

Do not store passwords in markdown, git, wiki, or chat. Notion Projects / Accounts is the store. When editing the CLI, keep Cursor and Claude Code on the same command, update `templates/AGENTS.section.md` and `skills/notion-agent-passwords/SKILL.md` in the same change, and run `python3 -m unittest discover -s tests`. Never add code that reads credentials from a repo's `.env`, writes a token into a repo, or prints a password by default.
