# -*- coding: utf-8 -*-
"""只删自测留下的记录，不碰用户的练习记录；然后按剩下的 attempts 重建错题本（wrong 表）。
自测记录的特征：exam_id / item_id 以 TEST_ 开头；test_api_v2 练习模式打的分（qa bj2013_qa9 空录音 → score 0/full 0；
gkrecord 用 ["", "zzz", …] 答 → 1.5/6，无 exam_id）。
用法：python clean_selftest.py [--yes]      test_api_v2.py 跑完会自动调用 clean()"""
import os, sys, json, sqlite3

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_v2.db")


def clean(con=None, quiet=False, ids=None, minutes=120):
    own = con is None
    if own:
        con = sqlite3.connect(DB)
    cur = con.cursor()
    n4 = 0
    if ids:  # 指定题 id + 最近 N 分钟 + 练习模式（exam_id 为空）→ 我自己用 API 测的记录，不是用户练的
        q = "delete from attempts where exam_id is null and item_id in (%s) and created_at >= cast(strftime('%%s','now') as integer) - %d" % (
            ",".join("?" * len(ids)), minutes * 60)
        n4 = cur.execute(q, list(ids)).rowcount
    n = cur.execute("delete from attempts where exam_id like 'TEST%' or item_id like 'TEST%'").rowcount
    n2 = cur.execute("delete from attempts where item_id = 'bj2013_qa9' and score = 0 and full = 0").rowcount
    n3 = cur.execute("delete from attempts where type = 'gkrecord' and score = 1.5 and full = 6 and exam_id is null").rowcount
    # 重建错题本（和 server.py /api/grade 里的规则一致）
    cur.execute("delete from wrong")
    agg = {}
    for t, iid, result, created in cur.execute("select type, item_id, result, created_at from attempts order by created_at, id").fetchall():
        try:
            res = json.loads(result)
        except Exception:
            continue
        if res.get("unrecognized"):
            continue
        if t == "choice":
            good = bool(res.get("correct"))
        else:
            good = bool(res.get("full")) and (res.get("score", 0) / res["full"]) >= 0.72
        a = agg.setdefault((t, iid), [0, 0, created])
        a[0 if good else 1] += 1
        a[2] = created
    for (t, iid), (w, r, last) in agg.items():
        cur.execute("insert into wrong(type,item_id,wrong_count,right_count,status,last_at) values(?,?,?,?,?,?)",
                    (t, iid, w, r, "mastered" if (w >= 1 and r >= 2) else "open", last))
    con.commit()
    left = cur.execute("select count(*) from attempts").fetchone()[0]
    msg = "self-test rows deleted: %d (+%d qa, +%d gkrecord, +%d by-id) | wrong rebuilt: %d | attempts left: %d" % (n, n2, n3, n4, len(agg), left)
    if not quiet:
        print(msg)
    if own:
        con.close()
    return msg


if __name__ == "__main__":
    ids = sys.argv[sys.argv.index("--ids") + 1].split(",") if "--ids" in sys.argv else None
    minutes = int(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 120
    if "--yes" in sys.argv:
        clean(ids=ids, minutes=minutes)
    else:
        con = sqlite3.connect(DB)
        rows = con.execute("select id, type, item_id, exam_id, created_at from attempts where exam_id like 'TEST%' or item_id like 'TEST%' "
                           "or (item_id = 'bj2013_qa9' and score = 0 and full = 0) or (type = 'gkrecord' and score = 1.5 and full = 6 and exam_id is null) order by id").fetchall()
        print("self-test attempts:", len(rows), "(add --yes to delete)")
        if ids:
            for r in con.execute("select id, type, item_id, exam_id, created_at from attempts where exam_id is null and item_id in (%s) order by id" % ",".join("?" * len(ids)), ids).fetchall():
                print("  by-id:", r)
