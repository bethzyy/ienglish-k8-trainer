# -*- coding: utf-8 -*-
"""打印题目全文：python show_item.py id1,id2  或 python show_item.py --flag crit [--type qa]"""
import os, sys, json
C = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "content")
items = json.load(open(os.path.join(C, "items.json"), encoding="utf-8"))
by = {it["id"]: it for it in items}
args = sys.argv[1:]
if args and args[0] == "--flag":
    fl = json.load(open(os.path.join(C, "_verify_flags.json"), encoding="utf-8"))
    lv = args[1] if len(args) > 1 else "crit"
    tp = args[3].split(",") if "--type" in args else None
    ids = list(fl.get(lv, {}).keys())
    if tp:
        ids = [k for k in ids if by.get(k, {}).get("type") in tp]
    for k in ids[: int(os.environ.get("N", "60"))]:
        it = by.get(k, {})
        print("==", k, it.get("type"), "|", (it.get("question") or it.get("stem") or "")[:70])
        for m in fl[lv][k][:4]:
            print("   ", m[:300])
else:
    for i in ",".join(args).split(","):
        it = by.get(i)
        if not it:
            print("no such item", i); continue
        t = dict(it)
        t["text"] = (t.get("text") or "")[:1500]
        print(json.dumps(t, ensure_ascii=False, indent=1))
