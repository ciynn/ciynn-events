"""
Daily Nucleus for members: saved scores, friends, the real spread of scores, and daily reminders.

Routes (added to members.ROUTES, so they live under /api/members/ and use the same sessions):
    POST game/scores    {"scores": {"3": {"score": 9, "isomers": 1}, ...}}   save days played (signed in)
    GET  game/dist?day=n   how many players scored what on day n; counts only once 5 people have played (public)
    GET  friends        your friends with their recent scores, plus requests both ways (signed in)
    POST friends/add    {"username": "..."}   ask someone to be friends, or accept if they already asked you
    POST friends/answer {"username": "...", "accept": true}
    POST friends/remove {"username": "..."}
    GET  push/key       the public key browsers need to subscribe to reminders
    POST push/subscribe {"subscription": {"endpoint": "https://..."}, "hour": 9}
    POST push/unsubscribe {"endpoint": "https://..."}

Reminders are Web Push messages with no content: the browser's service worker (sw.js on the website) shows
"Today's Daily Nucleus is ready". The server only keeps each browser's push address (encrypted) and the hour asked for,
and skips anyone who has already played that day. Friends see each other's username, name and scores, nothing else.
"""
import base64
import datetime as dt
import hashlib
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

import members
import vault
from members import Fail, who

START = dt.date(2027, 1, 2)           # day 1 of the game (game.py START)
LONDON = ZoneInfo("Europe/London")
MAX_SCORE, MAX_ISOMERS = 25, 5
MIN_FOR_SPREAD = 5                    # fewer players than this and the spread could give away someone's score
MAX_FRIENDS = 200
HOURS = set(range(6, 23))
CONTACT = "mailto:ChadwickInstituteNetwork@outlook.com"
VAPID_FILE = members.DATA / "vapid.pem"


def tables(con):
    con.executescript("""
    create table if not exists scores (user_id text not null, day integer not null, score integer not null,
        isomers integer not null default 0, at real not null, primary key (user_id, day));
    create index if not exists scores_day on scores(day);
    create table if not exists friends (a text not null, b text not null, ok integer not null default 0,
        created real not null, primary key (a, b));
    create table if not exists pushsubs (id text primary key, user_id text not null, data text not null,
        hour integer not null, last_day integer not null default 0);
    """)


def today() -> int:
    return (dt.datetime.now(LONDON).date() - START).days + 1


def uid_of(con, username: str):
    row = con.execute("select id from users where name_idx = ?", (vault.index("name", str(username).strip()),)).fetchone()
    return row[0] if row else None


def name_of(con, uid: str) -> dict:
    rec = members.load(con, uid)
    return {"username": rec["username"], "name": rec["profile"].get("full_name") or rec["username"]}


def scores_of(con, uid: str, since: int) -> dict:
    return {str(d): s for d, s in con.execute("select day, score from scores where user_id = ? and day >= ?", (uid, since))}


# ------------------------------------------------------------------------------------------------ scores
def r_scores(con, h, b, limit, path):
    uid = who(con, h)
    if limit("score"):
        raise Fail(429, "busy", "Too many saves. Please wait a few minutes.")
    given, now, t = b.get("scores"), time.time(), today()
    if not isinstance(given, dict) or len(given) > 400:
        raise Fail(400, "format")
    saved = 0
    for d, v in given.items():
        try:
            d = int(d)
            s = int(v["score"] if isinstance(v, dict) else v)
            iso = int(v.get("isomers", 0)) if isinstance(v, dict) else 0
        except (TypeError, ValueError, KeyError):
            continue
        if not (1 <= d <= t and 0 <= s <= MAX_SCORE and 0 <= iso <= MAX_ISOMERS):
            continue
        # the first score saved for a day stands: a day can't be replayed for a better one
        cur = con.execute("insert or ignore into scores values (?, ?, ?, ?, ?)", (uid, d, s, iso, now))
        saved += cur.rowcount
    return 200, {"ok": True, "saved": saved, "scores": scores_of(con, uid, 1)}, {}


def r_dist(con, h, b, limit, path):
    if limit("dist"):
        raise Fail(429, "busy")
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
    try:
        d = int(q.get("day", [today()])[0])
    except ValueError:
        raise Fail(400, "format")
    rows = con.execute("select score, count(*) from scores where day = ? group by score", (d,)).fetchall()
    n = sum(c for _, c in rows)
    return 200, {"ok": True, "day": d, "n": n, "counts": {str(s): c for s, c in rows} if n >= MIN_FOR_SPREAD else {}}, {}


# ------------------------------------------------------------------------------------------------ friends
def r_friends(con, h, b, limit, path):
    uid = who(con, h)
    since = today() - 59
    out = {"friends": [], "incoming": [], "outgoing": [], "me": dict(name_of(con, uid), scores=scores_of(con, uid, since))}
    for a, b2, ok in con.execute("select a, b, ok from friends where a = ? or b = ?", (uid, uid)).fetchall():
        other = b2 if a == uid else a
        try:
            person = name_of(con, other)
        except Fail:
            continue
        if ok:
            out["friends"].append(dict(person, scores=scores_of(con, other, since)))
        elif a == uid:
            out["outgoing"].append(person)
        else:
            out["incoming"].append(person)
    out["friends"].sort(key=lambda p: p["name"].lower())
    return 200, {"ok": True, "today": today(), **out}, {}


def pair(con, x: str, y: str):
    return con.execute("select a, b, ok from friends where (a = ? and b = ?) or (a = ? and b = ?)", (x, y, y, x)).fetchone()


def r_friend_add(con, h, b, limit, path):
    uid = who(con, h)
    if limit("friend"):
        raise Fail(429, "busy", "Too many friend requests. Please try again later.")
    other = uid_of(con, b.get("username", ""))
    if not other:
        raise Fail(404, "unknown", "There's no player with that username. Check the spelling with your friend.")
    if other == uid:
        raise Fail(400, "self", "That's you.")
    p = pair(con, uid, other)
    if p and p[2]:
        return 200, {"ok": True, "state": "friends"}, {}
    if p and p[0] == other:                                    # they asked first: this accepts
        con.execute("update friends set ok = 1 where a = ? and b = ?", (other, uid))
        return 200, {"ok": True, "state": "friends"}, {}
    if p:
        return 200, {"ok": True, "state": "asked"}, {}
    if con.execute("select count(*) from friends where a = ? or b = ?", (uid, uid)).fetchone()[0] >= MAX_FRIENDS:
        raise Fail(400, "full", f"You can have up to {MAX_FRIENDS} friends and requests.")
    con.execute("insert into friends values (?, ?, 0, ?)", (uid, other, time.time()))
    return 200, {"ok": True, "state": "asked"}, {}


def r_friend_answer(con, h, b, limit, path):
    uid = who(con, h)
    other = uid_of(con, b.get("username", ""))
    if other:
        if b.get("accept") is True:
            con.execute("update friends set ok = 1 where a = ? and b = ?", (other, uid))
        else:
            con.execute("delete from friends where a = ? and b = ? and ok = 0", (other, uid))
    return 200, {"ok": True}, {}


def r_friend_remove(con, h, b, limit, path):
    uid = who(con, h)
    other = uid_of(con, b.get("username", ""))
    if other:
        con.execute("delete from friends where (a = ? and b = ?) or (a = ? and b = ?)", (uid, other, other, uid))
    return 200, {"ok": True}, {}


# ------------------------------------------------------------------------------------------------ reminders (Web Push)
def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def vapid_key():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    if not VAPID_FILE.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        VAPID_FILE.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                 serialization.NoEncryption()))
        VAPID_FILE.chmod(0o600)
    return serialization.load_pem_private_key(VAPID_FILE.read_bytes(), None)


def public_key() -> str:
    from cryptography.hazmat.primitives import serialization
    return b64u(vapid_key().public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))


def vapid_header(endpoint: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    claims = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": CONTACT}).encode())
    r, s = decode_dss_signature(vapid_key().sign(f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256())))
    jwt = f"{head}.{claims}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
    return f"vapid t={jwt}, k={public_key()}"


def push(endpoint: str) -> int:
    """Send one empty push message; returns the push service's status code."""
    req = urllib.request.Request(endpoint, data=b"", method="POST",
                                 headers={"TTL": "43200", "Urgency": "normal", "Authorization": vapid_header(endpoint)})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def good_endpoint(e) -> bool:
    u = urllib.parse.urlsplit(str(e))
    return u.scheme == "https" and bool(u.netloc) and len(str(e)) < 800


def r_push_key(con, h, b, limit, path):
    return 200, {"ok": True, "key": public_key()}, {}


def r_push_subscribe(con, h, b, limit, path):
    uid = who(con, h)
    sub = b.get("subscription") or {}
    endpoint = sub.get("endpoint") if isinstance(sub, dict) else None
    try:
        hour = int(b.get("hour", 9))
    except (TypeError, ValueError):
        hour = 9
    if not good_endpoint(endpoint) or hour not in HOURS:
        raise Fail(400, "format", "Your browser sent a reminder address we can't use.")
    sid = hashlib.sha256(endpoint.encode()).hexdigest()
    con.execute("insert or replace into pushsubs (id, user_id, data, hour, last_day) values (?, ?, ?, ?, "
                "coalesce((select last_day from pushsubs where id = ?), 0))",
                (sid, uid, vault.seal({"endpoint": endpoint}, f"push:{sid}"), hour, sid))
    return 200, {"ok": True, "hour": hour}, {}


def r_push_unsubscribe(con, h, b, limit, path):
    uid = who(con, h)
    endpoint = str(b.get("endpoint", ""))
    if endpoint:
        con.execute("delete from pushsubs where id = ? and user_id = ?", (hashlib.sha256(endpoint.encode()).hexdigest(), uid))
    else:
        con.execute("delete from pushsubs where user_id = ?", (uid,))
    return 200, {"ok": True}, {}


def send_due():
    """Send today's reminders that are due this hour (London time) to members who haven't played yet."""
    now, t = dt.datetime.now(LONDON), today()
    con = members.db()
    try:
        tables(con)
        rows = con.execute("select id, user_id, data, hour from pushsubs where last_day < ?", (t,)).fetchall()
        for sid, uid, data, hour in rows:
            if not hour <= now.hour < hour + 3:               # due from its hour, for up to three hours if the server was off
                continue
            con.execute("update pushsubs set last_day = ? where id = ?", (t, sid))
            con.commit()
            if con.execute("select 1 from scores where user_id = ? and day = ?", (uid, t)).fetchone():
                continue
            code = push(vault.unseal(data, f"push:{sid}")["endpoint"])
            if code in (404, 410):                             # the browser has dropped the subscription
                con.execute("delete from pushsubs where id = ?", (sid,))
                con.commit()
    finally:
        con.close()


def start_reminders():
    def loop():
        while True:
            try:
                send_due()
            except Exception as e:                             # never let a bad subscription stop the server
                print("reminders:", type(e).__name__, e, flush=True)
            time.sleep(120)
    threading.Thread(target=loop, daemon=True, name="reminders").start()


# ------------------------------------------------------------------------------------------------ account hooks
def mine(con, uid: str) -> dict:
    """Everything the game keeps about a member, for their data download."""
    friends = []
    for a, b2, ok in con.execute("select a, b, ok from friends where a = ? or b = ?", (uid, uid)).fetchall():
        try:
            friends.append({"username": name_of(con, b2 if a == uid else a)["username"],
                            "state": "friends" if ok else ("you asked" if a == uid else "they asked")})
        except Fail:
            pass
    return {"scores": scores_of(con, uid, 1), "friends": friends,
            "reminders": [h for (h,) in con.execute("select hour from pushsubs where user_id = ?", (uid,))]}


def forget(con, uid: str):
    con.execute("delete from scores where user_id = ?", (uid,))
    con.execute("delete from friends where a = ? or b = ?", (uid, uid))
    con.execute("delete from pushsubs where user_id = ?", (uid,))


with members.db() as _c:
    tables(_c)

ROUTES = {("POST", "game/scores"): r_scores, ("GET", "game/dist"): r_dist, ("GET", "friends"): r_friends,
          ("POST", "friends/add"): r_friend_add, ("POST", "friends/answer"): r_friend_answer,
          ("POST", "friends/remove"): r_friend_remove, ("GET", "push/key"): r_push_key,
          ("POST", "push/subscribe"): r_push_subscribe, ("POST", "push/unsubscribe"): r_push_unsubscribe}
