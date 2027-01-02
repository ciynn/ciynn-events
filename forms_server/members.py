"""
Member accounts for the website's members' area (members.html), replacing Supabase.

Everything personal is encrypted at rest (vault.py): each account's email, username and profile are one sealed
record bound to that account; lookups use keyed hashes. Passwords are scrypt hashes. Sessions are random tokens held
only by the member's browser; the database keeps a hash of each, so a copy of it can't be used to sign in.

New accounts can edit their profile straight away. The directory and member exclusives open once the committee
approves the account (admin.py approve <username>), so a stranger can't sign up and read the directory. There's no
email sending: a forgotten password is a request the committee sees (admin.py requests) and answers with a one-time
reset link (admin.py reset <username>).

All routes are under /api/members/ and take or return JSON. Signed-in calls send "Authorization: Bearer <token>".
"""
import json
import re
import secrets
import sqlite3
import time
import uuid
from pathlib import Path

import vault

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DB = DATA / "members.db"
FILES = DATA / "files"
SESSION_DAYS = 30
RESET_HOURS = 48
LOCK_AFTER, LOCK_SECONDS = 8, 15 * 60
USERNAME = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
EMAIL = re.compile(r"^[^@\s]{1,80}@[^@\s]{1,120}\.[^@\s]{2,20}$")
SITE = "https://ciynn.com/members"

# the profile: name -> (kind, limit or choices). Anything not listed here is dropped.
TEXT = {"full_name": 120, "pronouns": 30, "department": 120, "organisation": 120, "year_of_study": 30,
        "group_or_supervisor": 120, "expected_finish": 30, "research_area": 200, "bio": 1200, "career_goals": 800,
        "heard_about_us": 120, "dietary": 300, "accessibility": 500}
CHOICE = {"status": {"undergraduate", "msc", "pgr", "postdoc", "staff", "industry", "other"},
          "travel": {"anywhere", "europe", "uk", "online"},
          "mentoring": {"none", "want", "offer", "both"}}
LISTS = {"interests": (20, 30), "skills": (30, 60), "professional_bodies": (12, 80), "email_updates": (10, 30)}
FLAGS = {"needs_consent", "in_directory"}
PATTERN = {"orcid": re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$"),
           "linkedin": re.compile(r"^https://([a-z]+\.)?linkedin\.com/\S{1,200}$"),
           "website": re.compile(r"^https://\S{3,300}$")}
DIRECTORY = ["username", "full_name", "pronouns", "status", "department", "organisation", "research_area", "skills",
             "mentoring", "linkedin", "orcid"]


def db():
    con = sqlite3.connect(DB, timeout=10)
    con.execute("pragma journal_mode=wal")
    con.executescript("""
    create table if not exists users (id text primary key, email_idx text unique not null, name_idx text unique not null,
        pw text not null, data text not null, approved integer not null default 0, listed integer not null default 0,
        created real not null, fails integer not null default 0, locked_until real not null default 0);
    create table if not exists sessions (token text primary key, user_id text not null, expires real not null);
    create table if not exists resets (token text primary key, user_id text not null, expires real not null);
    create table if not exists requests (id integer primary key, user_id text not null, created real not null);
    create table if not exists exclusives (id integer primary key, data text not null, published real not null, expires real);
    """)
    return con


DATA.mkdir(mode=0o700, exist_ok=True)
FILES.mkdir(mode=0o700, exist_ok=True)
with db():
    pass
DB.chmod(0o600)


class Fail(Exception):
    def __init__(self, code: int, error: str, message: str = ""):
        self.code, self.error, self.message = code, error, message


def load(con, uid: str) -> dict:
    row = con.execute("select data from users where id = ?", (uid,)).fetchone()
    if not row:
        raise Fail(401, "signed-out", "Please sign in again.")
    return vault.unseal(row[0], f"user:{uid}")


def store(con, uid: str, rec: dict):
    con.execute("update users set data = ?, listed = ? where id = ?",
                (vault.seal(rec, f"user:{uid}"), int(bool(rec["profile"].get("in_directory"))), uid))


def new_session(con, uid: str) -> dict:
    token = secrets.token_urlsafe(32)
    expires = time.time() + SESSION_DAYS * 86400
    con.execute("delete from sessions where expires < ?", (time.time(),))
    con.execute("insert into sessions values (?, ?, ?)", (vault.token_hash(token), uid, expires))
    return {"token": token, "expires": int(expires)}


def who(con, headers) -> str:
    auth = headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise Fail(401, "signed-out", "Please sign in.")
    row = con.execute("select user_id from sessions where token = ? and expires > ?",
                      (vault.token_hash(auth[7:].strip()), time.time())).fetchone()
    if not row:
        raise Fail(401, "signed-out", "Your session has ended. Please sign in again.")
    return row[0]


def check_new_password(pw) -> str:
    if not isinstance(pw, str) or not 10 <= len(pw) <= 200:
        raise Fail(400, "password", "Choose a password of at least 10 characters.")
    return pw


def clean_profile(given: dict, old: dict) -> dict:
    out = dict(old)
    for k, v in given.items():
        if k in TEXT:
            v = (str(v).strip()[:TEXT[k]] if v is not None else None) or None
        elif k in CHOICE:
            v = v if v in CHOICE[k] else None
        elif k in LISTS:
            n, size = LISTS[k]
            v = [str(x).strip()[:size] for x in (v or []) if str(x).strip()][:n] if isinstance(v, list) else []
        elif k in FLAGS:
            v = bool(v)
        elif k in PATTERN:
            v = str(v).strip() if v else None
            if v and not PATTERN[k].match(v):
                raise Fail(400, "field", {"orcid": "ORCID iDs look like 0000-0002-1825-0097.",
                                          "linkedin": "LinkedIn links start https://www.linkedin.com/",
                                          "website": "Websites need to start https://"}[k])
        elif k == "for_you":
            v = v if isinstance(v, dict) and len(json.dumps(v)) < 60000 else {}
        else:
            continue
        out[k] = v
    if not out.get("full_name"):
        out["full_name"] = old.get("full_name") or ""
    if not out.get("needs_consent"):
        out["dietary"] = out["accessibility"] = None
    return out


def public(rec: dict, approved: bool, created: float) -> dict:
    p = dict(rec["profile"], username=rec["username"])
    return {"account": {"email": rec["email"], "created": time.strftime("%Y-%m-%d", time.gmtime(created)),
                        "approved": bool(approved)}, "profile": p}


# ------------------------------------------------------------------------------------------------ routes
def handle(method: str, path: str, headers, body: dict, limit) -> tuple[int, object, dict]:
    """Returns (status, JSON object or bytes, extra headers). limit(bucket) -> True when a caller is over its limit."""
    route = path.split("?", 1)[0][len("/api/members/"):]
    fn = ROUTES.get((method, route))
    if not fn:
        return 404, {"ok": False}, {}
    con = db()
    try:
        result = fn(con, headers, body, limit, path)
        con.commit()
        return result
    except Fail as f:
        con.commit()                 # keeps counts such as failed sign-ins (routes check before they change anything)
        return f.code, {"ok": False, "error": f.error, "message": f.message}, {}
    finally:
        con.close()


def r_username(con, h, b, limit, path):
    name = str(b.get("name", "")).strip()
    if limit("name"):
        raise Fail(429, "busy", "Too many tries. Please wait a few minutes.")
    free = bool(USERNAME.match(name)) and not con.execute("select 1 from users where name_idx = ?",
                                                           (vault.index("name", name),)).fetchone()
    return 200, {"ok": True, "free": free}, {}


def r_signup(con, h, b, limit, path):
    if str(b.get("website", "")).strip():                      # the hidden box: only bots fill it in
        return 200, {"ok": True, "pending": True}, {}
    if limit("signup"):
        raise Fail(429, "busy", "Too many new accounts from here. Please try again later.")
    email, name = str(b.get("email", "")).strip(), str(b.get("username", "")).strip()
    full = str(b.get("full_name", "")).strip()[:120]
    if not EMAIL.match(email):
        raise Fail(400, "email", "That email address doesn't look right.")
    if not USERNAME.match(name):
        raise Fail(400, "username", "Usernames are 3 to 30 letters, numbers, dots, dashes or underscores.")
    if not full:
        raise Fail(400, "name", "Please give your name.")
    if b.get("agree") is not True:
        raise Fail(400, "agree", "Please agree to the privacy notice to create an account.")
    pw = vault.hash_password(check_new_password(b.get("password")))
    if con.execute("select 1 from users where email_idx = ?", (vault.index("email", email),)).fetchone():
        raise Fail(409, "exists", "There's already an account with that email. Sign in, or ask us to reset your password.")
    if con.execute("select 1 from users where name_idx = ?", (vault.index("name", name),)).fetchone():
        raise Fail(409, "taken", "That username is taken. Try another.")
    uid = uuid.uuid4().hex
    # the network's emails only if the box was ticked: consent can't be assumed (PECR)
    mail = ["events"] if b.get("mailing") is True else []
    rec = {"email": email, "username": name, "profile": clean_profile({"full_name": full, "email_updates": mail}, {})}
    con.execute("insert into users (id, email_idx, name_idx, pw, data, created) values (?, ?, ?, ?, ?, ?)",
                (uid, vault.index("email", email), vault.index("name", name), pw, vault.seal(rec, f"user:{uid}"), time.time()))
    return 200, {"ok": True, **new_session(con, uid)}, {}


def r_login(con, h, b, limit, path):
    if limit("login"):
        raise Fail(429, "busy", "Too many attempts. Please wait a few minutes and try again.")
    email, pw = str(b.get("email", "")).strip(), str(b.get("password", ""))
    row = con.execute("select id, pw, fails, locked_until from users where email_idx = ?", (vault.index("email", email),)).fetchone()
    if not row:
        vault.check_password(pw, vault.DUMMY_HASH)            # same time either way
        raise Fail(401, "login", "That email and password don't match an account. Check them, or reset your password.")
    uid, stored, fails, locked = row
    if locked > time.time():
        raise Fail(429, "locked", "Too many wrong passwords. This account is paused for 15 minutes.")
    if not vault.check_password(pw, stored):
        fails += 1
        con.execute("update users set fails = ?, locked_until = ? where id = ?",
                    (0 if fails >= LOCK_AFTER else fails, time.time() + LOCK_SECONDS if fails >= LOCK_AFTER else 0, uid))
        raise Fail(401, "login", "That email and password don't match an account. Check them, or reset your password.")
    con.execute("update users set fails = 0, locked_until = 0 where id = ?", (uid,))
    return 200, {"ok": True, **new_session(con, uid)}, {}


def r_logout(con, h, b, limit, path):
    auth = h.get("Authorization", "")
    if auth.startswith("Bearer "):
        con.execute("delete from sessions where token = ?", (vault.token_hash(auth[7:].strip()),))
    return 200, {"ok": True}, {}


def r_me(con, h, b, limit, path):
    uid = who(con, h)
    approved, created = con.execute("select approved, created from users where id = ?", (uid,)).fetchone()
    return 200, {"ok": True, **public(load(con, uid), approved, created), "game": play_api.mine(con, uid)}, {}


def r_profile(con, h, b, limit, path):
    uid = who(con, h)
    rec = load(con, uid)
    given = b.get("profile")
    if not isinstance(given, dict):
        raise Fail(400, "format")
    rec["profile"] = clean_profile(given, rec["profile"])
    store(con, uid, rec)
    approved, created = con.execute("select approved, created from users where id = ?", (uid,)).fetchone()
    return 200, {"ok": True, **public(rec, approved, created)}, {}


def approved_user(con, h) -> str:
    uid = who(con, h)
    if not con.execute("select approved from users where id = ?", (uid,)).fetchone()[0]:
        raise Fail(403, "pending", "The committee hasn't approved your account yet. This opens once they have.")
    return uid


def r_directory(con, h, b, limit, path):
    approved_user(con, h)
    people = []
    for uid, data in con.execute("select id, data from users where listed = 1 and approved = 1"):
        rec = vault.unseal(data, f"user:{uid}")
        p = dict(rec["profile"], username=rec["username"])
        people.append({k: p.get(k) for k in DIRECTORY})
    people.sort(key=lambda p: (p.get("full_name") or "").lower())
    return 200, {"ok": True, "people": people}, {}


def r_exclusives(con, h, b, limit, path):
    approved_user(con, h)
    now, out = time.time(), []
    for xid, data, published in con.execute("select id, data, published from exclusives where published <= ? and "
                                            "(expires is null or expires > ?) order by published desc", (now, now)):
        x = vault.unseal(data, f"exclusive:{xid}")
        out.append({"id": xid, "title": x["title"], "kind": x.get("kind", "Resource"), "summary": x.get("summary"),
                    "body": x.get("body"), "link": x.get("link"), "file": x.get("file_name")})
    return 200, {"ok": True, "items": out}, {}


def r_file(con, h, b, limit, path):
    approved_user(con, h)
    m = re.search(r"[?&]id=(\d+)", path)
    row = m and con.execute("select data from exclusives where id = ?", (int(m.group(1)),)).fetchone()
    if not row:
        raise Fail(404, "missing")
    xid = int(m.group(1))
    x = vault.unseal(row[0], f"exclusive:{xid}")
    f = FILES / f"{xid}.bin"
    if not x.get("file_name") or not f.exists():
        raise Fail(404, "missing")
    return 200, vault.open_bytes(f.read_bytes(), f"file:{xid}"), {"Content-Type": "application/octet-stream"}


def r_email(con, h, b, limit, path):
    uid = who(con, h)
    email = str(b.get("email", "")).strip()
    if not vault.check_password(str(b.get("password", "")), con.execute("select pw from users where id = ?", (uid,)).fetchone()[0]):
        raise Fail(401, "password", "Your current password isn't right.")
    if not EMAIL.match(email):
        raise Fail(400, "email", "That email address doesn't look right.")
    if con.execute("select 1 from users where email_idx = ? and id != ?", (vault.index("email", email), uid)).fetchone():
        raise Fail(409, "exists", "Another account already uses that email.")
    rec = load(con, uid)
    rec["email"] = email
    con.execute("update users set email_idx = ? where id = ?", (vault.index("email", email), uid))
    store(con, uid, rec)
    return 200, {"ok": True}, {}


def r_password(con, h, b, limit, path):
    uid = who(con, h)
    if not vault.check_password(str(b.get("current", "")), con.execute("select pw from users where id = ?", (uid,)).fetchone()[0]):
        raise Fail(401, "password", "Your current password isn't right.")
    con.execute("update users set pw = ? where id = ?", (vault.hash_password(check_new_password(b.get("password"))), uid))
    con.execute("delete from sessions where user_id = ?", (uid,))               # sign out everywhere else
    return 200, {"ok": True, **new_session(con, uid)}, {}


def r_forgot(con, h, b, limit, path):
    if limit("forgot"):
        raise Fail(429, "busy", "Too many requests. Please try again later.")
    row = con.execute("select id from users where email_idx = ?", (vault.index("email", str(b.get("email", ""))),)).fetchone()
    if row and not con.execute("select 1 from requests where user_id = ?", row).fetchone():
        con.execute("insert into requests (user_id, created) values (?, ?)", (row[0], time.time()))
    return 200, {"ok": True}, {}                                                  # the same answer either way


def r_reset(con, h, b, limit, path):
    if limit("reset"):
        raise Fail(429, "busy", "Too many tries. Please wait a few minutes.")
    th = vault.token_hash(str(b.get("token", "")))
    row = con.execute("select user_id from resets where token = ? and expires > ?", (th, time.time())).fetchone()
    if not row:
        raise Fail(400, "expired", "That reset link has expired or been used. Ask us for a new one.")
    uid = row[0]
    con.execute("update users set pw = ?, fails = 0, locked_until = 0 where id = ?",
                (vault.hash_password(check_new_password(b.get("password"))), uid))
    con.execute("delete from resets where user_id = ?", (uid,))
    con.execute("delete from requests where user_id = ?", (uid,))
    con.execute("delete from sessions where user_id = ?", (uid,))
    return 200, {"ok": True, **new_session(con, uid)}, {}


def r_delete(con, h, b, limit, path):
    uid = who(con, h)
    if not vault.check_password(str(b.get("password", "")), con.execute("select pw from users where id = ?", (uid,)).fetchone()[0]):
        raise Fail(401, "password", "Your password isn't right.")
    delete_user(con, uid)
    return 200, {"ok": True}, {}


def delete_user(con, uid: str):
    play_api.forget(con, uid)
    for t in ("sessions", "resets", "requests"):
        con.execute(f"delete from {t} where user_id = ?", (uid,))
    con.execute("delete from users where id = ?", (uid,))


ROUTES = {("POST", "username"): r_username, ("POST", "signup"): r_signup, ("POST", "login"): r_login,
          ("POST", "logout"): r_logout, ("GET", "me"): r_me, ("POST", "profile"): r_profile,
          ("GET", "directory"): r_directory, ("GET", "exclusives"): r_exclusives, ("GET", "file"): r_file,
          ("POST", "email"): r_email, ("POST", "password"): r_password, ("POST", "forgot"): r_forgot,
          ("POST", "reset"): r_reset, ("POST", "delete"): r_delete}

import play_api  # noqa: E402  (scores, friends and reminders for the daily game; it uses the helpers above)
ROUTES.update(play_api.ROUTES)
