"""End-to-end check against a tiny fake Notion server: setup, new-project, add, list, get.
Run: python3 -m unittest discover -s tests"""
import json, os, subprocess, sys, tempfile, threading, unittest, uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DBS, PAGES = {}, []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(data)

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


class Flow(unittest.TestCase):
    def test_flow(self):
        srv = HTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
        home = tempfile.mkdtemp()
        env = {**os.environ, "HOME": home, "NOTION_API_BASE": f"http://127.0.0.1:{srv.server_port}", "NOTION_ACCOUNTS_TOKEN": "ntn_test",
               "PYTHONPATH": str(ROOT / "src"), "SAAS_PASSWORD_MANAGER_CONFIG": f"{home}/cfg.json"}
        def run(*a, inp=None):
            r = subprocess.run([sys.executable, "-m", "saas_password_manager", *a], env=env, input=inp, capture_output=True, text=True, cwd=home)
            self.assertEqual(r.returncode, 0, r.stderr); return r.stdout
        run("setup", "--parent", "https://notion.so/Vault-" + "ab" * 16)
        self.assertEqual(oct(os.stat(f"{home}/cfg.json").st_mode)[-3:], "600")
        run("new-project", "Demo", "--description", "test")
        run("add", "Demo", "--service", "Vercel", "--username", "me", "--password-stdin", inp="s3cret\n")
        self.assertIn("Vercel", run("list", "Demo")); self.assertNotIn("s3cret", run("list", "Demo"))
        self.assertEqual(run("get", "Demo", "vercel", "--field", "password").strip(), "s3cret")
        self.assertIn("password: s3cret", run("get", "Demo", "Vercel"))


if __name__ == "__main__":
    unittest.main()
