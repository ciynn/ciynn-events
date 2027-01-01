"""
Export the website's form responses to CSV, one file per form, in exports/ (next to this script).

    python3 export.py              every form
    python3 export.py join         one form
    python3 export.py --summary    how many responses each form has, and the latest

    python3 export.py --clean      delete the exported CSVs again

Run it on the p520 (ssh remote-pc), or from anywhere: ssh remote-pc 'python3 ~/ciynn_forms/export.py --summary'
Responses are stored encrypted (vault.py); the CSVs this writes are readable, so delete them (--clean) when done.
"""
import csv
import json
import sqlite3
import sys
from pathlib import Path

import vault

HERE = Path(__file__).resolve().parent
con = sqlite3.connect(HERE / "data" / "forms.db")
out = HERE / "exports"
if "--clean" in sys.argv:
    for f in out.glob("*.csv"):
        f.unlink()
        print("deleted", f)
    sys.exit()
rows = con.execute("select id, created_utc, form, data from submissions order by id").fetchall()

if "--summary" in sys.argv:
    counts = {}
    for _, when, form, _ in rows:
        n, _last = counts.get(form, (0, ""))
        counts[form] = (n + 1, when)
    for form, (n, last) in sorted(counts.items()):
        print(f"{form:32s} {n:4d}   latest {last}")
    print(f"{'total':32s} {len(rows):4d}")
    sys.exit()

want = set(a for a in sys.argv[1:] if not a.startswith("-"))
out.mkdir(mode=0o700, exist_ok=True)
by_form: dict[str, list] = {}
for rid, when, form, data in rows:
    if not want or form in want:
        by_form.setdefault(form, []).append((rid, when, vault.unseal(data, "form:" + form) if data.startswith(vault.PREFIX) else json.loads(data)))
for form, items in by_form.items():
    cols = list(dict.fromkeys(k for _, _, d in items for k in d))
    path = out / f"{form}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "received (UTC)"] + cols)
        for rid, when, d in items:
            w.writerow([rid, when] + [d.get(c, "") for c in cols])
    path.chmod(0o600)
    print(f"{path}  ({len(items)} responses)")
