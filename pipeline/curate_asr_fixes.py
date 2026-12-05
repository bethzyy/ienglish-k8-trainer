# -*- coding: utf-8 -*-
"""人工过目 _asr_fixes.json：删掉不要的，补上人工的，写回。只跑一次。"""
import os, json, re
C = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "content")
P = os.path.join(C, "_asr_fixes.json")
s = json.load(open(P, encoding="utf-8"))

REJECT = {
    ("bj2009_g16", "Try With all the choices"), ("bj2009_g16", "the numbers of volunteer groups"),
    ("bj2010_g14", "or very popular"), ("bj2010_g95", "What class are you doing?"),
    ("voa_l1_01_1", "state. My new apartment."), ("voa_l1_11_1", "what are those in the books"),
    ("voa_l1_26_2", "look out for that I"), ("voa_l1_27_5", "This morning. Yesterday, I felt great."),
    ("voa_l1_33_1", "Anna"), ("voa_l1_38_1", "I was fine."),
    ("voa_l1_39_3", "Hair be good."), ("voa_l2_27_3", "call our captain"),
    ("zt_anhui_2015_13", "People in Britain Children usually eat"), ("zt_chongqing_2014_06", "The number seven does."),
    # 人名统一改成人工定的方向（见 ADD）
    ("voa_l1_03_1", "Marsha"), ("voa_l1_03_2", "Yes Marcia I want"), ("voa_l1_03_2", "and Marcia says"),
    ("voa_l1_39_2", "Hair-Be-Good"),
}
# 人工补充：VOA 人物名 —— 第 1~10 课是 Marsha，第 35/45 课是 Marcia（ worries too much 的那位）
ADD = {
    "voa_l1_03_1": [{"from": "Marcia", "to": "Marsha", "why": "人名统一 Marsha", "count": 1}],
    "voa_l1_03_2": [{"from": "Marcia", "to": "Marsha", "why": "人名统一 Marsha", "count": 2}],
    "voa_l1_35_2": [{"from": "Marsha", "to": "Marcia", "why": "人名统一 Marcia（原文多数）", "count": 1}],
}
out = {}
for k, fixes in s.items():
    keep = [f for f in fixes if (k, f["from"]) not in REJECT]
    keep += ADD.get(k, [])
    # 去掉重复的 o 'clock 条目
    seen = set()
    keep2 = []
    for f in keep:
        key = (f["from"], f["to"])
        if key in seen:
            continue
        seen.add(key)
        keep2.append(f)
    if keep2:
        out[k] = keep2
for k in ADD:
    if k not in out:
        out[k] = ADD[k]
json.dump(out, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("kept", sum(len(v) for v in out.values()), "fixes in", len(out), "texts")
for k in sorted(out):
    for f in out[k]:
        print("%-22s | %-40s -> %-40s | x%d" % (k, f["from"][:40], f["to"][:40], f["count"]))
