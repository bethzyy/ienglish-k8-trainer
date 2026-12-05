# -*- coding: utf-8 -*-
"""系统扫描：选择题解析里“故选 X / 答案 X / 应选 X”的字母是否等于标准答案；解析里提到的选项字母内容是否对得上。"""
import os, re, json
C = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "content")
items = json.load(open(os.path.join(C, "items.json"), encoding="utf-8"))
bad = 0
for it in items:
    if it["type"] != "choice":
        continue
    ex = it.get("explain") or ""
    ans = it.get("answer")
    letters = set(re.findall(r"(?:故选|应选|答案|正确答案|选)\s*[:：]?\s*([ABC])\b", ex))
    if letters and ans not in letters:
        bad += 1
        print("MISMATCH", it["id"], "answer", ans, "explain says", letters, "|", ex[:140])
    # 解析里“X 项 ... ”描述的内容和选项对不上（粗查：解析中引用的选项原文片段）
    for L, frag in re.findall(r"([ABC])\s*项[“\"「]([^”\"」]{3,40})[”\"」]", ex):
        i = "ABC".index(L)
        if i < len(it["options"]) and frag.strip() not in it["options"][i]:
            bad += 1
            print("FRAG", it["id"], L, "项引用", frag, "but option is", it["options"][i])
    if not ex.strip():
        bad += 1
        print("NOEXPLAIN", it["id"])
print("choice:", sum(1 for i in items if i["type"] == "choice"), "problems:", bad)
