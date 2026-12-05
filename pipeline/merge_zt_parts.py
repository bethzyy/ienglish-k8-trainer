# -*- coding: utf-8 -*-
"""把并行流水线（content/_zt_parts/）里每个分片的 assets_<base>.json / items_<base>.json 合并进
content/assets_zt.json 和 content/items_zt.json（按 id 去重，分片优先），然后跑 merge_items.py 之前的检查。
用法：python merge_zt_parts.py [--clean]   # --clean 合并后删掉分片文件
"""
import os, sys, json, glob, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTS = os.path.join(ROOT, "content", "_zt_parts")
A_OUT = os.path.join(ROOT, "content", "assets_zt.json")
I_OUT = os.path.join(ROOT, "content", "items_zt.json")


def load(p, default):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def main():
    clean = "--clean" in sys.argv
    assets = load(A_OUT, [])
    items = load(I_OUT, [])
    a_by = {a["id"]: a for a in assets}
    i_by = {it["id"]: it for it in items}
    na = ni = 0
    for p in sorted(glob.glob(os.path.join(PARTS, "assets_*.json"))):
        for a in load(p, []):
            f = os.path.join(ROOT, "content", a["file"])
            if not os.path.exists(f):
                print("WARN: audio missing, skip", a["id"])
                continue
            if a["id"] not in a_by:
                a_by[a["id"]] = a
                na += 1
    for p in sorted(glob.glob(os.path.join(PARTS, "items_*.json"))):
        for it in load(p, []):
            if it.get("asset") in a_by and it["id"] not in i_by:
                i_by[it["id"]] = it
                ni += 1
    assets = list(a_by.values())
    items = list(i_by.values())
    json.dump(assets, open(A_OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(items, open(I_OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    st = collections.Counter(it.get("status", "?") for it in items)
    src = collections.Counter(a["source"] for a in assets)
    print("merged from parts: +%d assets, +%d items -> assets %d, items %d  status %s" % (na, ni, len(assets), len(items), dict(st)))
    for s, n in sorted(src.items()):
        print("   %s: %d 段" % (s, n))
    if clean:
        for p in glob.glob(os.path.join(PARTS, "*.json")):
            os.remove(p)
        try:
            os.rmdir(PARTS)
        except OSError:
            pass
        print("parts cleaned")


if __name__ == "__main__":
    main()
