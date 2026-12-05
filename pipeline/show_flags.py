# -*- coding: utf-8 -*-
"""把复核标记（_verify_flags.json）里的题连同原文、DeepSeek 的意见打印出来，供人工逐题看。
用法：python show_flags.py crit|warn [n] [--type choice,qa] [--grep 关键词]"""
import os, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "content")
args = sys.argv[1:]
sev = args[0] if args else "crit"
n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1000
types = args[args.index("--type") + 1].split(",") if "--type" in args else None
g = args[args.index("--grep") + 1] if "--grep" in args else None
F = json.load(open(os.path.join(C, "_verify_flags.json"), encoding="utf-8"))
V = json.load(open(os.path.join(C, "_verify_llm.json"), encoding="utf-8"))
I = {it["id"]: it for it in json.load(open(os.path.join(C, "items.json"), encoding="utf-8"))}
c = 0
for iid, msgs in F.get(sev, {}).items():
    it = I.get(iid)
    if not it or (types and it["type"] not in types):
        continue
    if g and not any(g in m for m in msgs):
        continue
    print("=" * 100)
    print("%s  [%s]  %s" % (iid, it["type"], it.get("source", "")[:40]))
    for m in msgs:
        print("  !!", m)
    r = V.get(iid, {})
    for k in ("issue", "miss_example", "fp_example", "other_defensible", "why", "sample_errors", "bad_points", "cell_errors", "errors"):
        if r.get(k):
            print("  ds.%s: %s" % (k, json.dumps(r[k], ensure_ascii=False)[:300]))
    print("-" * 100)
    print("原文:", it.get("text", "")[:1200])
    if it["type"] == "choice":
        print("题目:", it["question"])
        for L, o in zip("ABC", it["options"]):
            print("   %s. %s%s" % (L, o, "   <== 标准答案" if L == it["answer"] else ""))
        if r.get("answer"):
            print("   DeepSeek 盲答:", r["answer"], "信心", r.get("confidence"))
        print("解析:", (it.get("explain") or "")[:200])
    elif it["type"] in ("qa", "gkqa"):
        print("题目:", it["question"]); print("参考答案:", it["ref_answers"]); print("关键词:", it["keywords"])
    elif it["type"] in ("retell", "gkretell"):
        print("要点:"); [print("   ", p["id"], p["text"], "|", p.get("alts")) for p in it["points"]]
        print("开头句:", it.get("opening")); print("范文:", it.get("sample"))
        if it.get("table"):
            for row in it["table"]["rows"]:
                print("   ", " | ".join(("[%s]" % c["answer"]) if isinstance(c, dict) and c.get("blank") else str(c) for c in row))
    elif it["type"] == "gkrecord":
        for row in it["table"]["rows"]:
            print("   ", " | ".join(("[%s] alts=%s" % (c["answer"], c.get("alts"))) if isinstance(c, dict) and c.get("blank") else str(c) for c in row))
    elif it["type"] == "read":
        print(it["text"])
    c += 1
    if c >= n:
        break
print("\nshown:", c)
