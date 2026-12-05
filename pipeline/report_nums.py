# -*- coding: utf-8 -*-
import os, json, collections
C = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "content")
items = json.load(open(os.path.join(C, "items.json"), encoding="utf-8"))
MR = json.load(open(os.path.join(C, "manual_review.json"), encoding="utf-8"))
MF = json.load(open(os.path.join(C, "manual_fixes.json"), encoding="utf-8"))
AF = json.load(open(os.path.join(C, "_asr_fixes.json"), encoding="utf-8"))
F = json.load(open(os.path.join(C, "_verify_flags.json"), encoding="utf-8"))
byid = {it["id"]: it for it in items}
allsrc = {}
for f in ("items_bj.json", "items_voa.json", "items_zt.json", "items_read.json", "items_gk.json"):
    for it in json.load(open(os.path.join(C, f), encoding="utf-8")):
        allsrc[it["id"]] = it
print("READY", len(items), dict(collections.Counter(it["type"] for it in items)))
def src_of(it):
    s = it.get("source", "")
    return "北京真题" if "北京" in s else ("外地真题" if "中考" in s else ("VOA" if "VOA" in s else "AI 原创"))
print("READY by source", dict(collections.Counter(src_of(it) for it in items)))
print("READY by source x type", dict(collections.Counter((src_of(it), it["type"]) for it in items)))
print("HELD manual_review", len(MR), dict(collections.Counter(allsrc.get(k, {}).get("type", "?") for k in MR)), dict(collections.Counter(src_of(allsrc.get(k, {"source": ""})) for k in MR)))
fx = [k for k in MF if k != "_note" and k in byid]
print("FIXED in ready", len(fx), dict(collections.Counter(byid[k]["type"] for k in fx)))
print("ASR fixes", sum(len(v) for v in AF.values()), "in", len(AF), "texts; items touched", sum(1 for it in items if it.get("asr_fix")))
print("regen", sum(1 for it in items if it.get("regen")))
print("crit", {k: len(v) for k, v in F.items() if k == "crit"}, "warn", len(F.get("warn", {})), dict(collections.Counter(byid.get(k, {}).get("type") for k in F.get("warn", {}))))
print("crit ids", list(F.get("crit", {}).keys()))
