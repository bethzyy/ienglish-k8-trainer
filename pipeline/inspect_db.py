# -*- coding: utf-8 -*-
"""看表结构 / 自测记录关联的错题行。用法：python inspect_db.py"""
import os, sqlite3, time

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_v2.db")
con = sqlite3.connect(DB)
cur = con.cursor()
for t in ("wrong", "attempts", "exams"):
    print(cur.execute("select sql from sqlite_master where name=?", (t,)).fetchone()[0])
ids = [r[0] for r in cur.execute("select distinct item_id from attempts where exam_id like 'TEST%'")]
q = ",".join("?" * len(ids))
print("wrong rows for self-test items:")
for r in cur.execute("select * from wrong where item_id in (%s)" % q, ids).fetchall():
    print("  ", r)
print("all wrong rows:", cur.execute("select count(*) from wrong").fetchone()[0])
print("attempts total:", cur.execute("select count(*) from attempts").fetchone()[0], " today:",
      cur.execute("select count(*) from attempts where created_at > ?", (time.time() - 86400,)).fetchone()[0])
