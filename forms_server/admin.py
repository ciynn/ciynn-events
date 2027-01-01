"""
Committee tools for member accounts. Run on the p520:  ssh remote-pc  then  cd ~/ciynn_forms

    python3 admin.py init-keys                 create the encryption keys (once; then back them up, see below)
    python3 admin.py list                      every account: username, name, email, approved, listed, joined
    python3 admin.py pending                   accounts waiting for approval
    python3 admin.py approve <username>        open the directory and exclusives to them
    python3 admin.py unapprove <username>
    python3 admin.py requests                  "forgotten password" requests
    python3 admin.py reset <username>          print a one-time reset link (48 hours) to email them
    python3 admin.py delete <username>         delete an account and everything in it
    python3 admin.py add-exclusive "<title>" [--kind Recording] [--summary "..."] [--link https://...] [--file path] [--days N]
    python3 admin.py exclusives                list them
    python3 admin.py remove-exclusive <id>
    python3 admin.py show-keys                 print the key file, to copy into a password manager

Keys: ~/.config/ciynn-forms/keys.json. Without it nothing stored can be read, so keep a copy offline.
"""
import argparse
import secrets
import sys
import time

import vault

if len(sys.argv) > 1 and sys.argv[1] == "init-keys":
    print("created" if vault.init_keys() else "already there", vault.KEYFILE)
    sys.exit()

import members  # noqa: E402  (needs the keys)


def find(con, username: str) -> str:
    row = con.execute("select id from users where name_idx = ?", (vault.index("name", username),)).fetchone()
    if not row:
        sys.exit(f"No account called {username}")
    return row[0]


def accounts(con, where: str = ""):
    for uid, data, approved, listed, created in con.execute(f"select id, data, approved, listed, created from users {where} order by created"):
        r = vault.unseal(data, f"user:{uid}")
        yield uid, r, approved, listed, created


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--kind", default="Resource")
    ap.add_argument("--summary")
    ap.add_argument("--body")
    ap.add_argument("--link")
    ap.add_argument("--file")
    ap.add_argument("--days", type=int)
    a = ap.parse_args()
    con = members.db()
    day = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))

    if a.cmd in ("list", "pending"):
        rows = list(accounts(con, "where approved = 0" if a.cmd == "pending" else ""))
        for _, r, ok, listed, created in rows:
            print(f"{r['username']:20s} {r['profile'].get('full_name', '')[:28]:28s} {r['email'][:36]:36s} "
                  f"{'approved' if ok else 'PENDING ':8s} {'listed' if listed else '      '} {day(created)}")
        print(f"{len(rows)} account(s)")
    elif a.cmd in ("approve", "unapprove"):
        con.execute("update users set approved = ? where id = ?", (int(a.cmd == "approve"), find(con, a.arg)))
        con.commit()
        print(a.cmd + "d", a.arg)
    elif a.cmd == "requests":
        for _, uid, created in con.execute("select id, user_id, created from requests order by created").fetchall():
            r = members.load(con, uid)
            print(f"{day(created)}  {r['username']:20s} {r['email']}   ->  python3 admin.py reset {r['username']}")
    elif a.cmd == "reset":
        uid = find(con, a.arg)
        token = secrets.token_urlsafe(32)
        con.execute("delete from resets where user_id = ?", (uid,))
        con.execute("insert into resets values (?, ?, ?)", (vault.token_hash(token), uid, time.time() + members.RESET_HOURS * 3600))
        con.commit()
        r = members.load(con, uid)
        print(f"Email this to {r['email']} (works once, for {members.RESET_HOURS} hours):\n\n  {members.SITE}#reset={token}\n")
    elif a.cmd == "delete":
        uid = find(con, a.arg)
        if input(f"Delete {a.arg} and everything in their account? Type their username: ").strip() != a.arg:
            sys.exit("Not deleted.")
        members.delete_user(con, uid)
        con.commit()
        print("deleted", a.arg)
    elif a.cmd == "add-exclusive":
        if not a.arg:
            sys.exit("Give a title.")
        if a.link and not a.link.startswith("https://"):
            sys.exit("Links must start https://")
        x = {"title": a.arg, "kind": a.kind, "summary": a.summary, "body": a.body, "link": a.link}
        cur = con.execute("insert into exclusives (data, published, expires) values ('', ?, ?)",
                          (time.time(), time.time() + a.days * 86400 if a.days else None))
        xid = cur.lastrowid
        if a.file:
            from pathlib import Path
            src = Path(a.file).expanduser()
            (members.FILES / f"{xid}.bin").write_bytes(vault.seal_bytes(src.read_bytes(), f"file:{xid}"))
            (members.FILES / f"{xid}.bin").chmod(0o600)
            x["file_name"] = src.name
        con.execute("update exclusives set data = ? where id = ?", (vault.seal(x, f"exclusive:{xid}"), xid))
        con.commit()
        print(f"added exclusive {xid}: {a.arg}")
    elif a.cmd == "exclusives":
        for xid, data, published, expires in con.execute("select id, data, published, expires from exclusives order by id"):
            x = vault.unseal(data, f"exclusive:{xid}")
            print(f"{xid:4d}  {day(published)}  {x['kind']:12s} {x['title']}  {x.get('file_name') or x.get('link') or ''}"
                  f"{'  until ' + day(expires) if expires else ''}")
    elif a.cmd == "remove-exclusive":
        xid = int(a.arg)
        con.execute("delete from exclusives where id = ?", (xid,))
        con.commit()
        (members.FILES / f"{xid}.bin").unlink(missing_ok=True)
        print("removed", xid)
    elif a.cmd == "show-keys":
        print(vault.KEYFILE.read_text())
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
