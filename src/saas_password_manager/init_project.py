"""Initialize a product repo: Notion project, AGENTS.md, .env. Account import is AI-driven."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".next",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".tox",
    ".omc",
}

ACCOUNT_NAMES = {
    "accounts.md",
    "credentials.md",
    "manual_signups.md",
}

ENV_EXAMPLE = """# saas-password-manager (Notion). Real values live in gitignored .env
NOTION_ACCOUNTS_TOKEN=
NOTION_PROJECTS_DB=
NOTION_ACCOUNTS_DB=
NOTION_PROJECT_PAGE_URL=
NOTION_PROJECTS_HUB_URL=
"""


def repo_root() -> Path:
    here = Path.cwd().resolve()
    for folder in [here, *here.parents]:
        if (folder / ".git").exists():
            return folder
    return here


def package_root() -> Path:
    return Path(__file__).resolve().parents[2]


def git_remote(root: Path) -> str:
    proc = subprocess.run(
        ["git", "-C", str(root), "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
    )
    url = (proc.stdout or "").strip()
    url = re.sub(r"https://[^/@]+@", "https://", url)
    if url.endswith(".git"):
        url = url[:-4]
    return url


def scan_account_files(root: Path) -> list[Path]:
    found = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name.lower() in ACCOUNT_NAMES:
            found.append(path)
    return sorted(found)


def ensure_gitignore(root: Path) -> None:
    path = root / ".gitignore"
    block = "\n# local secrets\n.env\n.env.*\n!.env.example\n"
    if not path.exists():
        path.write_text(".env\n.env.*\n!.env.example\n")
        return
    text = path.read_text()
    if re.search(r"(?m)^/?\.env(\.\*|\*)?\s*$", text):  # `.env`, `.env.*` or `.env*` on a line of its own
        return
    path.write_text(text.rstrip() + block)


def ensure_env_example(root: Path) -> None:
    path = root / ".env.example"
    if path.exists() and "NOTION_ACCOUNTS_TOKEN=" in path.read_text():
        return
    if path.exists():
        path.write_text(path.read_text().rstrip() + "\n\n" + ENV_EXAMPLE)
        return
    path.write_text(ENV_EXAMPLE)


def upsert_dotenv(root: Path, cfg: dict, page_url: str, hub_url: str) -> None:
    path = root / ".env"
    values = {
        "NOTION_ACCOUNTS_TOKEN": cfg["token"],
        "NOTION_PROJECTS_DB": cfg["projects_db"],
        "NOTION_ACCOUNTS_DB": cfg["accounts_db"],
        "NOTION_PROJECT_PAGE_URL": page_url,
        "NOTION_PROJECTS_HUB_URL": hub_url,
    }
    text = path.read_text() if path.exists() else ""
    added = False
    for key, val in values.items():
        if re.search(rf"(?m)^{re.escape(key)}=", text):
            continue
        if not added:
            if text and not text.endswith("\n"):
                text += "\n"
            text += "\n# saas-password-manager (Notion)\n"
            added = True
        text += f"{key}={val}\n"
    if added or not path.exists():
        path.write_text(text)


def ensure_claude(root: Path) -> None:
    path = root / "CLAUDE.md"
    line = "Accounts: follow AGENTS.md (saas-passwords).\n"
    if path.exists():
        if "saas-passwords" in path.read_text():
            return
        path.write_text(line + "\n" + path.read_text())
        return
    path.write_text("# Claude Code\n\n" + line)


def render_agents_section(name: str, page_url: str, hub_url: str) -> str:
    template = (package_root() / "templates/AGENTS.section.md").read_text()
    return (
        template.replace("REPLACE_PROJECT_NAME", name)
        .replace("REPLACE_NOTION_PAGE_URL", page_url)
        .replace("REPLACE_NOTION_HUB_URL", hub_url)
        .rstrip()
        + "\n"
    )


def ensure_agents(root: Path, name: str, page_url: str, hub_url: str) -> None:
    section = render_agents_section(name, page_url, hub_url)
    path = root / "AGENTS.md"
    if not path.exists():
        path.write_text("# Agent Rules\n\n" + section)
        return

    text = path.read_text()
    marker = "## Project accounts (Notion)"
    if marker in text:
        # Replace existing section through the next top-level ## heading.
        start = text.index(marker)
        rest = text[start + len(marker) :]
        m = re.search(r"\n## (?!#)", rest)
        end = start + len(marker) + m.start() if m else len(text)
        path.write_text(text[:start] + section + (text[end:].lstrip("\n") and "\n" + text[end:].lstrip("\n") or ""))
        return

    path.write_text(section + "\n" + text.lstrip())


def find_project(cfg: dict, name: str, query_all, title_of):
    needle = name.strip().lower()
    for row in query_all(cfg, cfg["projects_db"]):
        if title_of(row, "Name").strip().lower() == needle:
            return row
    return None


def print_agent_import_hint(name: str, files: list[Path], root: Path) -> None:
    print("import\tagent_required")
    print(
        "hint\tRead each accounts file yourself and run "
        f"`saas-passwords add {name} --service …` per login. "
        "Do not use regex. See AGENTS.md → Importing accounts.md."
    )
    if not files:
        print("files\t(none)")
        return
    for path in files:
        print(f"file\t{path.relative_to(root)}")


def run_init(cfg: dict, args, *, api, query_all, title_of, rt) -> None:
    root = repo_root()
    name = args.name or root.name
    hub = (
        args.hub
        or cfg.get("hub_url")
        or __import__("os").environ.get("NOTION_PROJECTS_HUB_URL")
        or ""
    )
    description = args.description or f"{name} product accounts."
    repo = args.repo or git_remote(root)

    files = scan_account_files(root)

    if args.cmd == "scan":
        print(f"root\t{root}")
        print(f"project\t{name}")
        if not files:
            print("files\t(none)")
        for path in files:
            print(f"file\t{path.relative_to(root)}")
        print("hint\tAgent: read these files and `saas-passwords add` each login (see AGENTS.md).")
        return

    page = find_project(cfg, name, query_all, title_of)
    created = False
    if page is None:
        props = {
            "Name": {"title": [{"type": "text", "text": {"content": name}}]},
            "Status": {"select": {"name": "Active"}},
            "Description": rt(description),
        }
        if repo:
            props["Repo"] = {"url": repo}
        if args.dry_run:
            print(f"would_create_project\t{name}")
        else:
            page = api(cfg, "POST", "/pages", {"parent": {"database_id": cfg["projects_db"]}, "properties": props})
            created = True
    page_url = (page or {}).get("url") or ""

    if args.cmd == "init" and not args.dry_run:
        ensure_gitignore(root)
        ensure_env_example(root)
        upsert_dotenv(root, cfg, page_url, hub)
        ensure_claude(root)
        ensure_agents(root, name, page_url, hub)

    if args.cmd == "import" and not args.dry_run and page_url:
        # Refresh AGENTS so AI import instructions stay current.
        ensure_agents(root, name, page_url, hub)

    print(f"project\t{name}\t{page_url}\t{'created' if created else 'existing'}")
    if args.dry_run:
        print("dry_run\t1")
    print_agent_import_hint(name, files, root)
