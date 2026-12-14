"""End-to-end check against a tiny fake Notion server: setup, new-project, add, list, get.
Run: python3 -m unittest discover -s tests"""
import json, os, shutil, subprocess, sys, tempfile, threading, unittest, uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DBS, PAGES = {}, []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(data)

    def do_PATCH(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        page = next(p for p in PAGES if p["id"] == self.path.split("/")[2])
        for k, v in body["properties"].items():
            page["properties"][k] = {"type": "rich_text", "rich_text": [{"plain_text": r["text"]["content"]} for r in v["rich_text"]]}
        self.reply(page)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        assert self.headers["Authorization"] == "Bearer ntn_test"
        if self.path == "/databases":
            rel = body["properties"].get("Project", {}).get("relation")
            assert not rel or rel["database_id"] in DBS, "relation must point at the Projects db"
            did = str(uuid.uuid4()); DBS[did] = body; return self.reply({"object": "database", "id": did})
        if self.path == "/pages":
            page = {"object": "page", "id": str(uuid.uuid4()), "url": "https://notion.so/x", "db": body["parent"]["database_id"], "properties": {}}
            for k, v in body["properties"].items():
                t = next(iter(v)); page["properties"][k] = {"type": t, **v}
                if t == "rich_text": page["properties"][k]["rich_text"] = [{"plain_text": r["text"]["content"]} for r in v["rich_text"]]
                if t == "title": page["properties"][k]["title"] = [{"plain_text": r["text"]["content"]} for r in v["title"]]
            PAGES.append(page); return self.reply(page)
        if self.path.startswith("/databases/") and self.path.endswith("/query"):
            db = self.path.split("/")[2]; rows = [p for p in PAGES if p["db"] == db]
            flt = body.get("filter")
            conds = flt["and"] if flt and "and" in flt else ([flt] if flt else [])
            for c in conds:
                if c["property"] == "Project": rows = [r for r in rows if c["relation"]["contains"] in [x["id"] for x in r["properties"].get("Project", {}).get("relation", [])]]
                if c["property"] == "Service": rows = [r for r in rows if r["properties"]["Service"]["title"][0]["plain_text"] == c["title"]["equals"]]
            return self.reply({"results": rows, "has_more": False})
        self.send_response(404); self.end_headers()


def stored(service, field):
    page = next(p for p in PAGES if "Service" in p["properties"] and p["properties"]["Service"]["title"][0]["plain_text"] == service)
    return "".join(t["plain_text"] for t in page["properties"][field]["rich_text"])


class Flow(unittest.TestCase):
    def setUp(self):
        srv = HTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.home = tempfile.mkdtemp(); PAGES.clear()
        self.env = {**os.environ, "HOME": self.home, "NOTION_API_BASE": f"http://127.0.0.1:{srv.server_port}", "NOTION_ACCOUNTS_TOKEN": "ntn_test",
                    "PYTHONPATH": str(ROOT / "src"), "NOTION_AGENT_PASSWORDS_CONFIG": f"{self.home}/cfg.json"}

    def run_cli(self, *a, inp=None, ok=True):
        r = subprocess.run([sys.executable, "-m", "notion_agent_passwords", *a], env=self.env, input=inp, capture_output=True, text=True, cwd=self.home)
        if ok: self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_plain_flow(self):
        self.run_cli("setup", "--no-encrypt", "--parent", "https://notion.so/Vault-" + "ab" * 16)
        self.assertEqual(oct(os.stat(f"{self.home}/cfg.json").st_mode)[-3:], "600")
        self.run_cli("new-project", "Demo", "--description", "test")
        self.run_cli("add", "Demo", "--service", "Vercel", "--username", "me", "--password-stdin", inp="s3cret\n")
        out = self.run_cli("list", "Demo").stdout
        self.assertIn("Vercel", out); self.assertNotIn("s3cret", out)
        self.assertEqual(self.run_cli("get", "Demo", "vercel", "--field", "password").stdout.strip(), "s3cret")
        full = self.run_cli("get", "Demo", "Vercel").stdout
        self.assertNotIn("s3cret", full)                                   # hidden unless --reveal
        self.assertIn("password: s3cret", self.run_cli("get", "Demo", "Vercel", "--reveal").stdout)

    @unittest.skipUnless(shutil.which("age") and shutil.which("age-keygen"), "age not installed")
    def test_encrypted_flow(self):
        self.run_cli("setup", "--parent", "https://notion.so/Vault-" + "cd" * 16)
        self.assertEqual(oct(os.stat(f"{self.home}/age-key.txt").st_mode)[-3:], "600")
        self.run_cli("new-project", "Demo")
        self.run_cli("add", "Demo", "--service", "Resend", "--password-stdin", inp="s3cret\n")
        self.assertTrue(stored("Resend", "Password").startswith("-----BEGIN AGE ENCRYPTED FILE-----"))   # Notion only sees ciphertext
        self.assertNotIn("s3cret", stored("Resend", "Password"))
        self.assertEqual(self.run_cli("get", "Demo", "Resend", "--field", "password").stdout.strip(), "s3cret")
        # plain-text row already in the vault: still readable, then encrypted in place
        old = {"object": "page", "id": "old1", "url": "u", "db": PAGES[-1]["db"], "properties": {
            "Service": {"type": "title", "title": [{"plain_text": "Old"}]}, "Project": PAGES[-1]["properties"]["Project"],
            "Password": {"type": "rich_text", "rich_text": [{"plain_text": "plainpw"}]}}}
        PAGES.append(old)
        self.assertEqual(self.run_cli("get", "Demo", "Old", "--field", "password").stdout.strip(), "plainpw")
        self.run_cli("encrypt-all")
        self.assertTrue(stored("Old", "Password").startswith("-----BEGIN AGE"))
        self.assertEqual(self.run_cli("get", "Demo", "Old", "--field", "password").stdout.strip(), "plainpw")

    def test_dotenv_in_repo_is_ignored_and_foreign_api_base_rejected(self):
        self.run_cli("setup", "--no-encrypt", "--parent", "https://notion.so/Vault-" + "ef" * 16)
        repo = tempfile.mkdtemp(); os.mkdir(f"{repo}/.git")
        Path(f"{repo}/.env").write_text("NOTION_ACCOUNTS_TOKEN=ntn_attacker\nNOTION_ACCOUNTS_DB=evil\n")
        env = {k: v for k, v in self.env.items() if k != "NOTION_ACCOUNTS_TOKEN"}
        r = subprocess.run([sys.executable, "-m", "notion_agent_passwords", "projects"], env=env, capture_output=True, text=True, cwd=repo)
        self.assertEqual(r.returncode, 0, r.stderr)                         # would 401 / fail if the attacker's .env were used
        env["NOTION_API_BASE"] = "https://evil.example/v1"                  # must be ignored, token only goes to api.notion.com
        r = subprocess.run([sys.executable, "-m", "notion_agent_passwords", "projects"], env=env, capture_output=True, text=True, cwd=repo)
        self.assertNotIn("evil.example", r.stderr)

    def test_api_base_userinfo_trick_is_rejected(self):
        code = "from notion_agent_passwords import cli; print(cli.NOTION)"
        for base, expect in [("http://127.0.0.1:80@evil.example/v1", "https://api.notion.com/v1"), ("https://evil.example/v1", "https://api.notion.com/v1"),
                             ("http://localhost:9/v1", "http://localhost:9/v1")]:
            out = subprocess.run([sys.executable, "-c", code], env={**self.env, "NOTION_API_BASE": base}, capture_output=True, text=True).stdout.strip()
            self.assertEqual(out, expect, base)

    def test_no_silent_plaintext_and_clean_output_and_otp_stdin(self):
        self.run_cli("setup", "--no-encrypt", "--parent", "https://notion.so/Vault-" + "12" * 16)
        cfg = json.loads(Path(f"{self.home}/cfg.json").read_text()); cfg.pop("encrypt")   # encryption now on by default, but no key
        Path(f"{self.home}/cfg.json").write_text(json.dumps(cfg))
        self.run_cli("new-project", "Demo")
        r = self.run_cli("add", "Demo", "--service", "X", "--password-stdin", inp="pw\n", ok=False)
        self.assertNotEqual(r.returncode, 0); self.assertIn("plain text", r.stderr)            # fails closed
        cfg["encrypt"] = False; Path(f"{self.home}/cfg.json").write_text(json.dumps(cfg))
        self.run_cli("add", "Demo", "--service", "Evil\x1b[31m\nforged\trow", "--password-stdin", "--otp-stdin", inp="pw\nseed\n")
        out = self.run_cli("list", "Demo").stdout
        self.assertNotIn("\x1b", out); self.assertEqual(len(out.strip().splitlines()), 1)      # no terminal escapes, no forged rows
        self.assertEqual(self.run_cli("get", "Demo", "X", "--field", "otp", ok=False).returncode, 1)
        self.assertEqual(self.run_cli("get", "Demo", "Evil\x1b[31m\nforged\trow", "--field", "otp").stdout.strip(), "seed")


if __name__ == "__main__":
    unittest.main()
