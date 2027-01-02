"""
CIYNN form server: receives sign-ups from the website's forms and stores them in a private SQLite database.

Runs on the p520 as a user service (ciynn-forms.service), listening on 127.0.0.1 only. Tailscale Funnel publishes
it to the internet over HTTPS, so nothing else on the machine is reachable.

    POST /api/submit   {"form": "join", "fields": {...}, "website": "", "ms": 5400}  -> {"ok": true}
    GET  /api/health   -> {"ok": true}
    /api/members/...   member accounts (members.py), and the game's scores, friends and reminders (play_api.py)

Form answers are encrypted before they are stored (vault.py); read them with export.py.

Protection: only the website's own address may call it (CORS), bodies are capped at 64 KB, a hidden "website"
box catches bots, forms sent within 3 seconds of the page opening are refused, and each address may send at most
12 forms an hour. IP addresses are never stored: a salted hash is held in memory for an hour, to spot floods.
Read responses with export.py (CSV per form) over SSH.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import members
import vault

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DB = DATA / "forms.db"
PORT = int(os.environ.get("CIYNN_FORMS_PORT", "8787"))
ORIGINS = {"https://ciynn.com", "https://www.ciynn.com", "https://ciynn.github.io", "http://localhost:8000", "http://127.0.0.1:8000"}
FORM_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,60}$")
EMAIL = re.compile(r"^[^@\s]{1,80}@[^@\s]{1,120}\.[^@\s]{2,20}$")
MAX_BODY, MAX_FIELDS, MAX_KEY, MAX_VALUE = 64 * 1024, 40, 200, 6000
RATE, WINDOW = 12, 3600
LIMITS = {"form": (12, 3600), "signup": (5, 3600), "login": (20, 900), "name": (60, 900), "forgot": (5, 3600), "reset": (10, 900),
          "score": (60, 3600), "dist": (240, 900), "friend": (40, 3600)}

DATA.mkdir(mode=0o700, exist_ok=True)
SALT_FILE = DATA / "salt"
if not SALT_FILE.exists():
    SALT_FILE.write_text(secrets.token_hex(16))
    SALT_FILE.chmod(0o600)
SALT = SALT_FILE.read_text().strip()
lock = threading.Lock()
hits: dict[str, list[float]] = {}


def db():
    con = sqlite3.connect(DB)
    con.execute("""create table if not exists submissions (
        id integer primary key, created_utc text not null, form text not null, data text not null, who text not null)""")
    return con


with db() as c:
    pass
DB.chmod(0o600)


def too_many(who: str, bucket: str = "form") -> bool:
    rate, window = LIMITS[bucket]
    key, now = bucket + who, time.time()
    with lock:
        recent = [t for t in hits.get(key, []) if now - t < window]
        recent.append(now)
        hits[key] = recent
        if len(hits) > 20000:                     # forget old callers
            for k in [k for k, v in hits.items() if now - v[-1] > 3600]:
                del hits[k]
        return len(recent) > rate


class Handler(BaseHTTPRequestHandler):
    server_version = "ciynn-forms"
    sys_version = ""

    def log_message(self, fmt, *args):            # no IPs in the log
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args if "%" in fmt else fmt))

    def cors(self):
        origin = self.headers.get("Origin", "")
        if origin in ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Max-Age", "86400")

    def reply(self, code: int, obj, extra: dict | None = None):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.cors()
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if "Content-Type" not in (extra or {}):
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        if (self.path == "/api/submit" or self.path.startswith("/api/members/")) and self.headers.get("Origin", "") in ORIGINS:
            self.send_response(204)
            self.cors()
            self.end_headers()
        else:
            self.reply(404, {"ok": False})

    def visitor(self) -> str:
        ip = (self.headers.get("X-Forwarded-For", "").split(",")[0].strip() or self.client_address[0])
        return hashlib.sha256((SALT + ip).encode()).hexdigest()[:16]

    def members(self, method: str, body: dict):
        if self.headers.get("Origin", "") not in ORIGINS:
            return self.reply(403, {"ok": False, "error": "origin"})
        who = self.visitor()
        code, obj, extra = members.handle(method, self.path, self.headers, body, lambda bucket: too_many(who, bucket))
        self.reply(code, obj, extra)

    def do_GET(self):
        if self.path.startswith("/api/members/"):
            return self.members("GET", {})
        self.reply(200, {"ok": True}) if self.path == "/api/health" else self.reply(404, {"ok": False})

    def do_POST(self):
        if self.path != "/api/submit" and not self.path.startswith("/api/members/"):
            return self.reply(404, {"ok": False})
        if self.headers.get("Origin", "") not in ORIGINS:
            return self.reply(403, {"ok": False, "error": "origin"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BODY:
            return self.reply(413, {"ok": False, "error": "size"})
        if self.path.startswith("/api/members/"):
            try:
                body = json.loads(self.rfile.read(n))
                assert isinstance(body, dict)
            except Exception:
                return self.reply(400, {"ok": False, "error": "format"})
            return self.members("POST", body)
        who = self.visitor()
        if too_many(who):
            return self.reply(429, {"ok": False, "error": "busy"})
        try:
            msg = json.loads(self.rfile.read(n))
            form, fields = str(msg.get("form", "")), msg.get("fields")
            assert FORM_ID.match(form) and isinstance(fields, dict) and 0 < len(fields) <= MAX_FIELDS
        except Exception:
            return self.reply(400, {"ok": False, "error": "format"})
        if str(msg.get("website", "")).strip():              # the hidden box: only bots fill it in
            return self.reply(200, {"ok": True})
        if not isinstance(msg.get("ms"), (int, float)) or msg["ms"] < 3000:
            return self.reply(400, {"ok": False, "error": "fast"})
        clean = {}
        for k, v in fields.items():
            if isinstance(v, list):
                v = ", ".join(str(x) for x in v)
            k, v = str(k)[:MAX_KEY], str(v)[:MAX_VALUE]
            clean[k] = v
        emails = [v for k, v in clean.items() if "email" in k.lower()]
        if not emails or not all(EMAIL.match(e.strip()) for e in emails):
            return self.reply(400, {"ok": False, "error": "email"})
        with db() as con:
            con.execute("insert into submissions (created_utc, form, data, who) values (?, ?, ?, ?)",
                        (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), form, vault.seal(clean, "form:" + form), ""))   # the address hash stays in memory only
        self.log_message("stored %s (visitor address %s)", form, "passed through" if self.headers.get("X-Forwarded-For") else "not passed")
        self.reply(200, {"ok": True})


if __name__ == "__main__":
    vault.load_keys()                             # stop now, clearly, if the key file is missing
    members.play_api.start_reminders()            # daily Daily Nucleus reminders (Web Push)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    print(f"ciynn-forms listening on 127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
