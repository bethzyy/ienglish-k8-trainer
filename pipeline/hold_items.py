# -*- coding: utf-8 -*-
"""临时把某些素材的题从 content/items.json 里下架（status=hold），学习机刷新后就抽不到。
用途：音频重新切过、文件名没变，学习机的一天缓存会放旧录音 → 等 app 重载（URL 带 ?v=）后再 merge 回来。
用法：python hold_items.py zt_shanghai_2015_ zt_chongqing_2016_
"""
import os, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "content", "items.json")
prefixes = sys.argv[1:]
items = json.load(open(P, encoding="utf-8"))
n = 0
for it in items:
    if any((it.get("asset") or it.get("audio") or "").startswith(p) for p in prefixes):
        if it.get("status") == "ready":
            it["status"] = "hold"
            n += 1
json.dump(items, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("held", n, "items for", prefixes)
