#!/usr/bin/env python3
"""Store and fetch project logins from Notion Projects / Accounts databases.

Python standard library only, plus the `age` program. Passwords and 2FA notes are encrypted on your
machine with `age` before they reach Notion, so Notion holds ciphertext for those two fields.
Usernames, URLs, service names and notes are stored as plain text.

Config (nothing is read from a repo's .env, so a cloned repo cannot redirect your secrets):

  Environment: NOTION_ACCOUNTS_TOKEN, NOTION_PROJECTS_DB, NOTION_ACCOUNTS_DB
  or the JSON file $NOTION_AGENT_PASSWORDS_CONFIG, default
    ~/.config/notion-agent-passwords/config.json
  { "token": "...", "projects_db": "...", "accounts_db": "...",
    "age_recipient": "age1...", "age_identity": "/path/to/age-key.txt" }
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NOTION = "https://api.notion.com/v1"


def _local_base(url: str) -> bool:
    u = urllib.parse.urlparse(url)
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost") and not u.username and not u.password


_base = os.environ.get("NOTION_API_BASE", "")
if _base and _local_base(_base):  # tests only: the token can never be sent to another host
    NOTION = _base
VERSION = "2022-06-28"

CONFIG_CANDIDATES = [
    Path.home() / ".config/notion-agent-passwords/config.json",
]


def die(msg: str, code: int = 1) -> None:
    print(msg, file=sys.stderr)
    sys.exit(code)


def config_path() -> Path:
    env = os.environ.get("NOTION_AGENT_PASSWORDS_CONFIG")
    if env:
        return Path(env).expanduser()
    for path in CONFIG_CANDIDATES:
        if path.exists():
            return path
    return CONFIG_CANDIDATES[0]


def load_config() -> dict:
    cfg: dict = {}
    path = config_path()
    if path.exists():
        check_private(path)
        cfg = json.loads(path.read_text())

    token = os.environ.get("NOTION_ACCOUNTS_TOKEN") or cfg.get("token")
    projects_db = os.environ.get("NOTION_PROJECTS_DB") or cfg.get("projects_db")
    accounts_db = os.environ.get("NOTION_ACCOUNTS_DB") or cfg.get("accounts_db")
    if not token or not projects_db or not accounts_db:
        die(
            "Need NOTION_ACCOUNTS_TOKEN, NOTION_PROJECTS_DB and NOTION_ACCOUNTS_DB in the "
            f"environment, or token/projects_db/accounts_db in {path}. Run `notion-agent-passwords setup` first."
        )
    cfg["token"] = token
    cfg["projects_db"] = projects_db
    cfg["accounts_db"] = accounts_db
    cfg["encrypt"] = cfg.get("encrypt", True)
    cfg["age_recipient"] = os.environ.get("NOTION_AGENT_PASSWORDS_AGE_RECIPIENT") or cfg.get("age_recipient") or ""
    cfg["age_identity"] = os.path.expanduser(os.environ.get("NOTION_AGENT_PASSWORDS_AGE_IDENTITY") or cfg.get("age_identity") or str(path.parent / "age-key.txt"))
    cfg["version"] = os.environ.get("NOTION_VERSION") or cfg.get("notion_version") or VERSION
    return cfg


def check_private(path: Path) -> None:
    if path.stat().st_mode & 0o077:
        print(f"warning: {path} is readable by other users. Fix with: chmod 600 {path}", file=sys.stderr)
    if path.parent.stat().st_mode & 0o077:
        print(f"warning: {path.parent} is open to other users. Fix with: chmod 700 {path.parent}", file=sys.stderr)


def clean(text: str) -> str:
    """Notion data is untrusted: drop control characters (terminal escapes, fake rows) before printing."""
    return "".join(c if c.isprintable() else " " for c in text)


ARMOR = "-----BEGIN AGE ENCRYPTED FILE-----"


def age_bin(name: str) -> str:
    found = shutil.which(name)
    if not found:
        die(f"`{name}` not found. Install age (https://github.com/FiloSottile/age, `apt install age` or `brew install age`), "
            "or run setup with --no-encrypt to store secrets as plain text.")
    return found


def encrypt(cfg: dict, value: str) -> str:
    """Encrypt to the configured age recipient. Refuses to store plain text unless the config says "encrypt": false."""
    if not value:
        return value
    if not cfg.get("age_recipient"):
        if cfg.get("encrypt") is False:
            return value
        die("No age_recipient configured, so this would be stored as plain text. Run `setup`, or set \"encrypt\": false in the config to allow plain text.")
    proc = subprocess.run([age_bin("age"), "-a", "-r", cfg["age_recipient"]], input=value.encode(), capture_output=True)
    if proc.returncode != 0:
        die(f"age failed to encrypt: {proc.stderr.decode().strip()}")
    return proc.stdout.decode().strip()


def decrypt(cfg: dict, value: str) -> str:
    if not value.startswith(ARMOR):
        if value and cfg.get("age_recipient"):
            print("warning: this value is stored as plain text although encryption is on. Run `encrypt-all`, and rotate the secret.", file=sys.stderr)
        return value
    if not Path(cfg["age_identity"]).is_file():
        die(f"This value is encrypted but the key {cfg['age_identity']} is missing. Copy your age key file back to this machine.")
    check_private(Path(cfg["age_identity"]))
    proc = subprocess.run([age_bin("age"), "-d", "-i", cfg["age_identity"]], input=value.encode(), capture_output=True)
    if proc.returncode != 0:
        die(f"age failed to decrypt: {proc.stderr.decode().strip()}")
    return proc.stdout.decode()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # never follow a redirect: it would carry the token to another host
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def api(cfg: dict, method: str, path: str, body: dict | None = None) -> dict:
    # urllib, not curl: the token and any password in the body never appear in the process list.
    req = urllib.request.Request(
        f"{NOTION}{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {cfg['token']}", "Notion-Version": cfg["version"], "Content-Type": "application/json"},
    )
    try:
        with OPENER.open(req, timeout=30) as resp:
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
    names = ", ".join(clean(title_of(r, "Name")) for r in rows) or "(none)"
    die(f"No project named {clean(name)!r}. Have: {names}")
    raise AssertionError


def rt(text: str) -> dict:
    text = text or ""
    chunks = [text[i:i + 2000] for i in range(0, len(text), 2000)] or [""]  # Notion caps one text block at 2000 chars
    return {"rich_text": [{"type": "text", "text": {"content": c}} for c in chunks]}


def cmd_projects(cfg: dict) -> None:
    rows = query_all(cfg, cfg["projects_db"])
    if not rows:
        print("(no projects)")
        return
    for row in rows:
        name = title_of(row, "Name")
        status = title_of(row, "Status")
        print(f"{clean(name)}\t{clean(status)}\t{row.get('url')}")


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
                    clean(title_of(row, "Service")),
                    clean(title_of(row, "Username")),
                    clean((props.get("URL") or {}).get("url") or ""),
                    row.get("url") or "",
                ]
            )
        )


FIELDS = {"service": "Service", "url": "URL", "username": "Username", "password": "Password", "otp": "2FA", "notes": "Notes"}


def cmd_get(cfg: dict, project: str, service: str, field: str = "", reveal: bool = False) -> None:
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
        die(f"No service {service!r} on {project}. Try: notion-agent-passwords list {project}")
    if len(rows) > 1:
        print(f"warning: {len(rows)} rows named {service!r} on {project}; using the first.", file=sys.stderr)
    row = rows[0]
    props = row.get("properties") or {}
    if field:
        # Print just the value, so it can be captured: TOKEN=$(notion-agent-passwords get proj Svc --field password)
        val = title_of(row, FIELDS[field])
        print(decrypt(cfg, val) if field in ("password", "otp") else val)
        return
    print(f"service: {clean(title_of(row, 'Service'))}")
    print(f"url: {clean((props.get('URL') or {}).get('url') or '')}")
    print(f"username: {clean(title_of(row, 'Username'))}")
    if reveal:
        print(f"password: {decrypt(cfg, title_of(row, 'Password'))}")
    else:
        print("password: (hidden. Use --field password to capture it, or --reveal to print it)")
    otp = title_of(row, "2FA")
    if otp:
        print(f"otp: {decrypt(cfg, otp) if reveal else '(hidden)'}")
    notes = title_of(row, "Notes")
    if notes:
        print(f"notes: {clean(notes)}")
    print(f"notion: {row.get('url') or ''}")


def cmd_add(cfg: dict, project: str, args: argparse.Namespace) -> None:
    page = find_project(cfg, project)
    if args.password_stdin:
        args.password = sys.stdin.readline().rstrip("\n")
    if args.otp_stdin:
        args.otp = sys.stdin.readline().rstrip("\n")  # read after the password line when both flags are used
    props = {
        "Service": {"title": [{"type": "text", "text": {"content": args.service}}]},
        "Project": {"relation": [{"id": page["id"]}]},
        "Username": rt(args.username or ""),
        "Password": rt(encrypt(cfg, args.password or "")),
        "Notes": rt(args.notes or ""),
    }
    if args.url:
        props["URL"] = {"url": args.url}
    if args.otp:
        props["2FA"] = rt(encrypt(cfg, args.otp))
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


def cmd_encrypt_all(cfg: dict, dry_run: bool) -> None:
    """Encrypt plain-text Password / 2FA values already in the vault. Notion keeps old versions in page history, so rotate those secrets."""
    if not cfg.get("age_recipient"):
        die("No age_recipient in the config. Run setup (without --no-encrypt) or add age_recipient first.")
    done = 0
    for row in query_all(cfg, cfg["accounts_db"]):
        props = {}
        for field in ("Password", "2FA"):
            val = title_of(row, field)
            if val and not val.startswith(ARMOR):
                props[field] = rt(encrypt(cfg, val))
        if not props:
            continue
        done += 1
        print(f"{'would encrypt' if dry_run else 'encrypting'}\t{clean(title_of(row, 'Service'))}")
        if not dry_run:
            api(cfg, "PATCH", f"/pages/{row['id']}", {"properties": props})
    print(f"{done} row(s) {'to encrypt' if dry_run else 'encrypted'}. Notion keeps earlier versions in page history, so rotate any secret that was stored as plain text.")


def page_id_from(text: str) -> str:
    """Notion page URL or id -> dashed uuid."""
    m = re.search(r"([0-9a-fA-F]{32})(?:[?#].*)?$", text.strip().replace("-", ""))
    if not m:
        die("Could not find a 32-character Notion page id in --parent.")
    h = m.group(1).lower()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


def db_title(text: str) -> list:
    return [{"type": "text", "text": {"content": text}}]


def cmd_setup(parent: str, dry_run: bool, encrypt_secrets: bool = True) -> None:
    """Create the Projects and Accounts databases under a Notion page and write the config file."""
    token = os.environ.get("NOTION_ACCOUNTS_TOKEN") or ""
    if not token and not dry_run:
        token = getpass.getpass("Notion integration token (input hidden): ").strip()
    if not token and not dry_run:
        die("No token given.")
    cfg = {"token": token, "version": os.environ.get("NOTION_VERSION") or VERSION}
    parent_id = page_id_from(parent)
    keyfile = config_path().parent / "age-key.txt"
    if not dry_run:
        os.umask(0o077)  # everything setup creates is private from the first byte
        config_path().parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if encrypt_secrets and not dry_run:
        age_bin("age"); age_bin("age-keygen")
        if keyfile.exists():
            die(f"{keyfile} already exists. Move it away first so setup does not overwrite your key.")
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
    recipient = ""
    if encrypt_secrets:
        proc = subprocess.run([age_bin("age-keygen"), "-o", str(keyfile)], capture_output=True, text=True)
        if proc.returncode != 0:
            die(f"age-keygen failed: {proc.stderr.strip()}")
        keyfile.chmod(0o600)
        m = re.search(r"age1[a-z0-9]+", proc.stderr + proc.stdout)
        recipient = m.group(0) if m else die("Could not read the public key from age-keygen.")
    pdb = api(cfg, "POST", "/databases", projects)["id"]
    accounts["properties"]["Project"]["relation"]["database_id"] = pdb
    adb = api(cfg, "POST", "/databases", accounts)["id"]
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    out = {"token": token, "projects_db": pdb, "accounts_db": adb, "notion_version": cfg["version"], "encrypt": encrypt_secrets}
    if recipient:
        out.update(age_recipient=recipient, age_identity=str(keyfile))
    path.write_text(json.dumps(out, indent=2) + "\n")
    path.chmod(0o600)
    print(f"Created Projects ({pdb}) and Accounts ({adb}).")
    print(f"Config written to {path} (mode 600).")
    if recipient:
        print(f"Encryption on. Your key is {keyfile}. BACK IT UP somewhere safe (not in Notion): without it the stored passwords cannot be read.")
    else:
        print("Encryption off: passwords are stored as plain text in Notion.")
    print("Next: notion-agent-passwords new-project MyProduct --description 'what it is'")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="notion-agent-passwords",
        description="Store and fetch project logins from Notion.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_setup = sub.add_parser("setup", help="Create the Projects and Accounts databases under a Notion page")
    p_setup.add_argument("--parent", required=True, help="URL or id of the Notion page that will hold both databases")
    p_setup.add_argument("--dry-run", action="store_true", help="Print what would be created and exit")
    p_setup.add_argument("--no-encrypt", action="store_true", help="Store passwords as plain text instead of encrypting them with age")

    p_enc = sub.add_parser("encrypt-all", help="Encrypt existing plain-text passwords and 2FA notes in place")
    p_enc.add_argument("--dry-run", action="store_true")

    sub.add_parser("projects", help="List Notion projects")
    p_list = sub.add_parser("list", help="List accounts (optionally for one project)")
    p_list.add_argument("project", nargs="?")

    p_get = sub.add_parser("get", help="Print one login (includes password)")
    p_get.add_argument("project")
    p_get.add_argument("service")
    p_get.add_argument("--field", choices=sorted(FIELDS), default="", help="Print only this field's value")
    p_get.add_argument("--reveal", action="store_true", help="Include the password in the full record")

    p_add = sub.add_parser("add", help="Add a login to a project")
    p_add.add_argument("project")
    p_add.add_argument("--service", required=True)
    p_add.add_argument("--username", default="")
    p_add.add_argument("--password", default="", help="Visible in shell history and `ps`; prefer --password-stdin")
    p_add.add_argument("--password-stdin", action="store_true", help="Read the password from the first line of stdin")
    p_add.add_argument("--url", default="")
    p_add.add_argument("--notes", default="")
    p_add.add_argument("--otp", default="", help="Visible in shell history and `ps`; prefer --otp-stdin")
    p_add.add_argument("--otp-stdin", action="store_true", help="Read the 2FA note from stdin (second line if --password-stdin is also used)")

    p_new = sub.add_parser("new-project", help="Create a project row")
    p_new.add_argument("name")
    p_new.add_argument("--description", default="")
    p_new.add_argument("--repo", default="")

    p_init = sub.add_parser(
        "init",
        help="Set up this repo: Notion project, AGENTS.md, CLAUDE.md (account import is AI via add)",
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
        cmd_setup(args.parent, args.dry_run, not args.no_encrypt)
        return
    cfg = load_config()
    if args.cmd == "projects":
        cmd_projects(cfg)
    elif args.cmd == "list":
        cmd_list(cfg, args.project)
    elif args.cmd == "get":
        cmd_get(cfg, args.project, args.service, args.field, args.reveal)
    elif args.cmd == "add":
        cmd_add(cfg, args.project, args)
    elif args.cmd == "encrypt-all":
        cmd_encrypt_all(cfg, args.dry_run)
    elif args.cmd == "new-project":
        cmd_new_project(cfg, args.name, args.description, args.repo)
    elif args.cmd in {"init", "import", "scan"}:
        from notion_agent_passwords.init_project import run_init

        run_init(cfg, args, api=api, query_all=query_all, title_of=title_of, rt=rt)


if __name__ == "__main__":
    main()
