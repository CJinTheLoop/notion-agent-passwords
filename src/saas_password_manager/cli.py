#!/usr/bin/env python3
"""Store and fetch SaaS project logins from Notion Projects / Accounts databases.

Works from Cursor, Claude Code, or a normal terminal. Python standard library only.

Config, first match wins per field:

  Product repo `.env` (walk up from cwd to `.git`):
    NOTION_ACCOUNTS_TOKEN, NOTION_PROJECTS_DB, NOTION_ACCOUNTS_DB
  Then `$SAAS_PASSWORD_MANAGER_CONFIG` or
    ~/.config/saas-password-manager/config.json

  JSON: { "token": "...", "projects_db": "...", "accounts_db": "..." }
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

NOTION = os.environ.get("NOTION_API_BASE", "https://api.notion.com/v1")
VERSION = "2022-06-28"

CONFIG_CANDIDATES = [
    Path.home() / ".config/saas-password-manager/config.json",
]


def die(msg: str, code: int = 1) -> None:
    print(msg, file=sys.stderr)
    sys.exit(code)


def find_dotenv() -> Path | None:
    here = Path.cwd().resolve()
    root = here
    for folder in [here, *here.parents]:
        if (folder / ".git").exists():
            root = folder
            break
    candidate = root / ".env"
    return candidate if candidate.is_file() else None


def load_env_file(path: Path) -> None:
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        if key and key not in os.environ:
            os.environ[key] = val


def config_path() -> Path:
    env = os.environ.get("SAAS_PASSWORD_MANAGER_CONFIG")
    if env:
        return Path(env).expanduser()
    for path in CONFIG_CANDIDATES:
        if path.exists():
            return path
    return CONFIG_CANDIDATES[0]


def load_config() -> dict:
    dotenv = find_dotenv()
    if dotenv:
        load_env_file(dotenv)

    cfg: dict = {}
    path = config_path()
    if path.exists():
        cfg = json.loads(path.read_text())

    if dotenv and cfg.get("token") and os.environ.get("NOTION_ACCOUNTS_TOKEN") not in (None, cfg["token"]):
        print(f"note: using the Notion token from {dotenv}, not from {path}", file=sys.stderr)
    token = os.environ.get("NOTION_ACCOUNTS_TOKEN") or cfg.get("token")
    projects_db = os.environ.get("NOTION_PROJECTS_DB") or cfg.get("projects_db")
    accounts_db = os.environ.get("NOTION_ACCOUNTS_DB") or cfg.get("accounts_db")
    if not token or not projects_db or not accounts_db:
        die(
            "Need NOTION_ACCOUNTS_TOKEN, NOTION_PROJECTS_DB, NOTION_ACCOUNTS_DB "
            "in this repo's .env, or token/projects_db/accounts_db in "
            f"{path}."
        )
    cfg["token"] = token
    cfg["projects_db"] = projects_db
    cfg["accounts_db"] = accounts_db
    cfg["version"] = os.environ.get("NOTION_VERSION") or cfg.get("notion_version") or VERSION
    return cfg


def api(cfg: dict, method: str, path: str, body: dict | None = None) -> dict:
    # urllib, not curl: the token and any password in the body never appear in the process list.
    req = urllib.request.Request(
        f"{NOTION}{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {cfg['token']}", "Notion-Version": cfg["version"], "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raw = e.read()
    except urllib.error.URLError as e:
        die(f"Could not reach Notion: {e.reason}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        die(f"Non-JSON from Notion: {raw[:400]!r}")
    if data.get("object") == "error":
        die(f"Notion: {data.get('message') or data}")
    return data


def plain(rich: list | None) -> str:
    if not rich:
        return ""
    return "".join(t.get("plain_text") or t.get("text", {}).get("content", "") for t in rich)


def title_of(page: dict, prop: str) -> str:
    p = (page.get("properties") or {}).get(prop) or {}
    t = p.get("type")
    if t == "title":
        return plain(p.get("title"))
    if t == "rich_text":
        return plain(p.get("rich_text"))
    if t == "url":
        return p.get("url") or ""
    if t == "select":
        sel = p.get("select") or {}
        return sel.get("name") or ""
    return ""


def query_all(cfg: dict, db: str, extra: dict | None = None) -> list:
    out = []
    cursor = None
    while True:
        body = {"page_size": 100}
        if extra:
            body.update(extra)
        if cursor:
            body["start_cursor"] = cursor
        data = api(cfg, "POST", f"/databases/{db}/query", body)
        out.extend(data.get("results") or [])
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return out


def find_project(cfg: dict, name: str) -> dict:
    rows = query_all(cfg, cfg["projects_db"])
    needle = name.strip().lower()
    for row in rows:
        if title_of(row, "Name").strip().lower() == needle:
            return row
    names = ", ".join(title_of(r, "Name") for r in rows) or "(none)"
    die(f"No project named {name!r}. Have: {names}")
    raise AssertionError


def rt(text: str) -> dict:
    return {"rich_text": [{"type": "text", "text": {"content": text or ""}}]}


def cmd_projects(cfg: dict) -> None:
    rows = query_all(cfg, cfg["projects_db"])
    if not rows:
        print("(no projects)")
        return
    for row in rows:
        name = title_of(row, "Name")
        status = title_of(row, "Status")
        print(f"{name}\t{status}\t{row.get('url')}")


def cmd_list(cfg: dict, project: str | None) -> None:
    extra = None
    if project:
        page = find_project(cfg, project)
        extra = {
            "filter": {
                "property": "Project",
                "relation": {"contains": page["id"]},
            }
        }
    rows = query_all(cfg, cfg["accounts_db"], extra)
    if not rows:
        print("(no accounts)")
        return
    for row in rows:
        props = row.get("properties") or {}
        print(
            "\t".join(
                [
                    title_of(row, "Service"),
                    title_of(row, "Username"),
                    (props.get("URL") or {}).get("url") or "",
                    row.get("url") or "",
                ]
            )
        )


FIELDS = {"service": "Service", "url": "URL", "username": "Username", "password": "Password", "otp": "2FA", "notes": "Notes"}


def cmd_get(cfg: dict, project: str, service: str, field: str = "") -> None:
    page = find_project(cfg, project)
    rows = query_all(
        cfg,
        cfg["accounts_db"],
        {
            "filter": {
                "and": [
                    {"property": "Project", "relation": {"contains": page["id"]}},
                    {"property": "Service", "title": {"equals": service}},
                ]
            }
        },
    )
    if not rows:
        all_rows = query_all(
            cfg,
            cfg["accounts_db"],
            {"filter": {"property": "Project", "relation": {"contains": page["id"]}}},
        )
        needle = service.strip().lower()
        rows = [r for r in all_rows if title_of(r, "Service").strip().lower() == needle]
    if not rows:
        die(f"No service {service!r} on {project}. Try: saas-passwords list {project}")
    row = rows[0]
    props = row.get("properties") or {}
    if field:
        # Print just the value, so it can be captured: TOKEN=$(saas-passwords get proj Svc --field password)
        print(title_of(row, FIELDS[field]))
        return
    print(f"service: {title_of(row, 'Service')}")
    print(f"url: {(props.get('URL') or {}).get('url') or ''}")
    print(f"username: {title_of(row, 'Username')}")
    print(f"password: {title_of(row, 'Password')}")
    otp = title_of(row, "2FA")
    if otp:
        print(f"otp: {otp}")
    notes = title_of(row, "Notes")
    if notes:
        print(f"notes: {notes}")
    print(f"notion: {row.get('url') or ''}")


def cmd_add(cfg: dict, project: str, args: argparse.Namespace) -> None:
    page = find_project(cfg, project)
    if args.password_stdin:
        args.password = sys.stdin.readline().rstrip("\n")
    props = {
        "Service": {"title": [{"type": "text", "text": {"content": args.service}}]},
        "Project": {"relation": [{"id": page["id"]}]},
        "Username": rt(args.username or ""),
        "Password": rt(args.password or ""),
        "Notes": rt(args.notes or ""),
    }
    if args.url:
        props["URL"] = {"url": args.url}
    if args.otp:
        props["2FA"] = rt(args.otp)
    data = api(cfg, "POST", "/pages", {"parent": {"database_id": cfg["accounts_db"]}, "properties": props})
    print(data.get("url") or data.get("id"))


def cmd_new_project(cfg: dict, name: str, description: str, repo: str) -> None:
    props = {
        "Name": {"title": [{"type": "text", "text": {"content": name}}]},
        "Status": {"select": {"name": "Active"}},
        "Description": rt(description or ""),
    }
    if repo:
        props["Repo"] = {"url": repo}
    data = api(cfg, "POST", "/pages", {"parent": {"database_id": cfg["projects_db"]}, "properties": props})
    print(data.get("url") or data.get("id"))


def page_id_from(text: str) -> str:
    """Notion page URL or id -> dashed uuid."""
    m = re.search(r"([0-9a-fA-F]{32})(?:[?#].*)?$", text.strip().replace("-", ""))
    if not m:
        die("Could not find a 32-character Notion page id in --parent.")
    h = m.group(1).lower()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


def db_title(text: str) -> list:
    return [{"type": "text", "text": {"content": text}}]


def cmd_setup(parent: str, dry_run: bool) -> None:
    """Create the Projects and Accounts databases under a Notion page and write the config file."""
    token = os.environ.get("NOTION_ACCOUNTS_TOKEN") or ""
    if not token and not dry_run:
        token = getpass.getpass("Notion integration token (input hidden): ").strip()
    if not token and not dry_run:
        die("No token given.")
    cfg = {"token": token, "version": os.environ.get("NOTION_VERSION") or VERSION}
    parent_id = page_id_from(parent)
    if config_path().exists() and not dry_run:
        die(f"{config_path()} already exists. Move it away first so setup does not overwrite your config.")
    projects = {
        "parent": {"type": "page_id", "page_id": parent_id},
        "title": db_title("Projects"),
        "properties": {
            "Name": {"title": {}},
            "Status": {"select": {"options": [{"name": "Active", "color": "green"}, {"name": "Paused", "color": "yellow"}, {"name": "Archived", "color": "gray"}]}},
            "Description": {"rich_text": {}},
            "Repo": {"url": {}},
        },
    }
    accounts = {
        "parent": {"type": "page_id", "page_id": parent_id},
        "title": db_title("Accounts"),
        "properties": {
            "Service": {"title": {}},
            "Project": {"relation": {"database_id": "PROJECTS_DB_ID", "type": "dual_property", "dual_property": {}}},
            "Username": {"rich_text": {}},
            "Password": {"rich_text": {}},
            "URL": {"url": {}},
            "2FA": {"rich_text": {}},
            "Notes": {"rich_text": {}},
        },
    }
    if dry_run:
        print(json.dumps({"projects": projects, "accounts": accounts}, indent=2))
        return
    pdb = api(cfg, "POST", "/databases", projects)["id"]
    accounts["properties"]["Project"]["relation"]["database_id"] = pdb
    adb = api(cfg, "POST", "/databases", accounts)["id"]
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"token": token, "projects_db": pdb, "accounts_db": adb, "notion_version": cfg["version"]}, indent=2) + "\n")
    path.chmod(0o600)
    print(f"Created Projects ({pdb}) and Accounts ({adb}).")
    print(f"Config written to {path} (mode 600).")
    print("Next: saas-passwords new-project MyProduct --description 'what it is'")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="saas-passwords",
        description="Store and fetch SaaS project logins from Notion.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_setup = sub.add_parser("setup", help="Create the Projects and Accounts databases under a Notion page")
    p_setup.add_argument("--parent", required=True, help="URL or id of the Notion page that will hold both databases")
    p_setup.add_argument("--dry-run", action="store_true", help="Print what would be created and exit")

    sub.add_parser("projects", help="List Notion projects")
    p_list = sub.add_parser("list", help="List accounts (optionally for one project)")
    p_list.add_argument("project", nargs="?")

    p_get = sub.add_parser("get", help="Print one login (includes password)")
    p_get.add_argument("project")
    p_get.add_argument("service")
    p_get.add_argument("--field", choices=sorted(FIELDS), default="", help="Print only this field's value")

    p_add = sub.add_parser("add", help="Add a login to a project")
    p_add.add_argument("project")
    p_add.add_argument("--service", required=True)
    p_add.add_argument("--username", default="")
    p_add.add_argument("--password", default="", help="Visible in shell history and `ps`; prefer --password-stdin")
    p_add.add_argument("--password-stdin", action="store_true", help="Read the password from the first line of stdin")
    p_add.add_argument("--url", default="")
    p_add.add_argument("--notes", default="")
    p_add.add_argument("--otp", default="")

    p_new = sub.add_parser("new-project", help="Create a project row")
    p_new.add_argument("name")
    p_new.add_argument("--description", default="")
    p_new.add_argument("--repo", default="")

    p_init = sub.add_parser(
        "init",
        help="Set up this repo: Notion project, AGENTS.md, .env (account import is AI via add)",
    )
    p_init.add_argument("--name", default="")
    p_init.add_argument("--description", default="")
    p_init.add_argument("--repo", default="")
    p_init.add_argument("--hub", default="")
    p_init.add_argument("--dry-run", action="store_true")

    p_import = sub.add_parser(
        "import",
        help="List local accounts.md paths for AI import (does not regex-parse secrets)",
    )
    p_import.add_argument("--name", default="")
    p_import.add_argument("--description", default="")
    p_import.add_argument("--repo", default="")
    p_import.add_argument("--hub", default="")
    p_import.add_argument("--dry-run", action="store_true")

    p_scan = sub.add_parser("scan", help="Find accounts.md paths only (no secret parsing)")
    p_scan.add_argument("--name", default="")
    p_scan.set_defaults(description="", repo="", hub="", dry_run=True)

    args = parser.parse_args()
    if args.cmd == "setup":
        cmd_setup(args.parent, args.dry_run)
        return
    cfg = load_config()
    if args.cmd == "projects":
        cmd_projects(cfg)
    elif args.cmd == "list":
        cmd_list(cfg, args.project)
    elif args.cmd == "get":
        cmd_get(cfg, args.project, args.service, args.field)
    elif args.cmd == "add":
        cmd_add(cfg, args.project, args)
    elif args.cmd == "new-project":
        cmd_new_project(cfg, args.name, args.description, args.repo)
    elif args.cmd in {"init", "import", "scan"}:
        from saas_password_manager.init_project import run_init

        run_init(cfg, args, api=api, query_all=query_all, title_of=title_of, rt=rt)


if __name__ == "__main__":
    main()
