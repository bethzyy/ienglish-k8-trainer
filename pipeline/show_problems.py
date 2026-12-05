# -*- coding: utf-8 -*-
"""看结构校验的问题明细。用法：python show_problems.py <类别前缀> [n]"""
import os, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = json.load(open(os.path.join(ROOT, "content", "_validate_struct.json"), encoding="utf-8"))
I = {it["id"]: it for it in json.load(open(os.path.join(ROOT, "content", "items.json"), encoding="utf-8"))}
kind = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 60
c = 0
for iid, ps in P.items():
    for x in ps:
        if x.startswith(kind):
            it = I[iid]
            print(iid, "|", (it.get("question") or it.get("topic") or "")[:70], "| kw", json.dumps(it.get("keywords"), ensure_ascii=False)[:100] if it.get("keywords") else "",
                  "| ans", json.dumps(it.get("answers") or it.get("ref_answers"), ensure_ascii=False)[:60] if (it.get("answers") or it.get("ref_answers")) else "", "|", x[:90])
            c += 1
            if c >= n:
                sys.exit(0)
