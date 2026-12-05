# -*- coding: utf-8 -*-
"""查最近的练习记录：每条 attempt 用的是哪道题、哪段音频、识别出什么。
用法：python recent_attempts.py [最近多少条=30] [--since HH:MM]
"""
import os, sys, json, sqlite3, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db = sqlite3.connect(os.path.join(ROOT, "data_v2.db"))
cur = db.cursor()
tabs = [r[0] for r in cur.execute("select name from sqlite_master where type='table'")]
print("tables:", tabs)
n = 30
since = None
if len(sys.argv) > 1 and sys.argv[1].isdigit():
    n = int(sys.argv[1])
if "--since" in sys.argv:
    since = sys.argv[sys.argv.index("--since") + 1]

items = {}
p = os.path.join(ROOT, "content", "items.json")
if os.path.exists(p):
    for it in json.load(open(p, encoding="utf-8")):
        items[it["id"]] = it

for t in tabs:
    cols = [c[1] for c in cur.execute("pragma table_info(%s)" % t)]
    rows = cur.execute("select * from %s order by rowid desc limit %d" % (t, n)).fetchall()
    print("\n==", t, "(last %d of %d)" % (len(rows), cur.execute("select count(*) from %s" % t).fetchone()[0]))
    print("cols:", cols)
    for r in rows:
        d = dict(zip(cols, r))
        ts = str(d.get("ts") or d.get("created") or d.get("time") or "")
        if since and ts and ts[11:16] < since:
            continue
        iid = d.get("item_id") or d.get("item") or ""
        it = items.get(iid, {})
        extra = d.get("extra") or d.get("meta") or ""
        print("-", ts, "|", t, "|", iid, "|", d.get("type", ""), "| score", d.get("score", ""))
        for k in ("transcript", "answer", "result", "duration"):
            if d.get(k) not in (None, ""):
                print("     %s: %s" % (k, str(d.get(k))[:200]))
        if extra and len(str(extra)) < 400:
            print("     extra:", extra)
        if it:
            print("     Q:", it.get("question", "")[:120])
            print("     audio:", it.get("audio") or it.get("file"), "| src:", (it.get("source") or "")[:40])
