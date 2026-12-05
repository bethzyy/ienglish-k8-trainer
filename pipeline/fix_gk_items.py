# -*- coding: utf-8 -*-
"""高考题库（items_gk.json）人工核对后的修订：脚本校验判 review 的题目，逐条看原文后手工修正，再标 ready。
记录在案（谁改的、为什么），以后重跑 build_items_gk.py 不会覆盖（它只补缺的 id；--force --only 才会重做）。
用法：python fix_gk_items.py
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_items_voa import toks, in_text
from build_items_gk import ans_in

OUT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer\content\items_gk.json"
items = json.load(open(OUT, encoding="utf-8"))
by = {it["id"]: it for it in items}


def B(ans):
    return {"blank": True, "answer": ans}


def points_of(rows):
    pts = []
    for r in rows:
        val = r[1] if isinstance(r[1], str) else r[1].get("answer", "")
        pts.append({"id": len(pts) + 1, "text": "%s: %s" % (r[0], val), "alts": [val]})
    return pts


def patch_pair(aid, rows=None, evidence=None, opening=None, sample=None, note=""):
    """同时修 gk_rec_ 和 gk_rt_（共用表格）。"""
    rec, rt = by["gk_rec_" + aid], by["gk_rt_" + aid]
    if rows is not None:
        rec["table"]["rows"] = rows
        rec["answers"] = [c["answer"] for r in rows for c in r if isinstance(c, dict) and c.get("blank")]
        rt["points"] = points_of(rows)
    if evidence is not None:
        rec["evidence"] = evidence
    if opening is not None:
        rt["opening"] = opening
    if sample is not None:
        rt["sample"] = sample
    for it in (rec, rt):
        it["status"] = "ready"; it["review_reasons"] = []; it["verified"] = "人工核对原文后修订（fix_gk_items.py）：" + note
    # 自检：4 个空都在原文里，依据句也在
    tt = toks(rec["text"])
    assert len(rec["answers"]) == 4, aid
    assert all(ans_in(a, tt) for a in rec["answers"]), (aid, rec["answers"])
    assert all(in_text(e, tt) for e in rec["evidence"]), (aid, rec["evidence"])
    print("patched", aid, rec["answers"])


# 1. 失物招领：原来的空 "lunch"（答非所问）、"empty"（原文没有这个词，原文是 nothing）→ 改成 bag / blue / six / nothing
patch_pair("bj2009_g98",
    rows=[["Place", "Hill restaurant"], ["Caller's name", "Tim Clark"], ["Lost item", B("bag")], ["Color", B("blue")],
          ["Meal at the restaurant", "Lunch"], ["Bought for", "his sister's birthday"], ["Found in", "the lost and found box"],
          ["Pick-up time", B("six")], ["Things inside", B("nothing")]],
    evidence=["I'm calling about my bag.", "It's blue.", "I'll come in and get it at six o'clock.", "No. There's nothing in it."],
    opening="Tim Clark is calling the lost and found desk of Hill restaurant about his bag.",
    sample="Tim Clark telephoned the lost and found desk of Hill restaurant because he thought he had left his bag there after having lunch. "
           "The bag was blue, and there was nothing inside it. He had bought it before lunch as a gift for his sister's birthday. "
           "The staff member looked in the lost and found box and found the bag there. Tim was very relieved and said he would come and get it at six o'clock. "
           "The staff member agreed and asked for his name again. Tim thanked him for his help.",
    note="空改为原文原词 bag/blue/six/nothing，范文按表格重写")

# 2. 采访新同学：开头句是改写（interviewing/named 不在原文）→ 用原文词重写
patch_pair("bj2010_g95", opening="Lucy is asking her new classmate Peter some questions about his football class.",
           note="开头句改用原文词")

# 3. 牙医预约：空 315 是房间号（单个词），校验器把数字拆成多个词误判；Last visit 的标签补全
patch_pair("bj2012_g95",
    rows=[["Purpose of call", "have a checkup"], ["Last visit (months ago)", B("four")], ["Patient's name", "Mr. Appelman"],
          ["Dentist", B("Lee")], ["Preferred time", "in the evening"], ["Appointment day", B("Monday")],
          ["Appointment time", "7.30 in the evening"], ["Room number", B("315")]],
    note="315 是房间号，校验器误判；标签补全为 months ago")

# 4. 入境卡：开头句里的 last week / airport 是编的 → 用原文能找到的词重写
patch_pair("bj2013_g95", opening="A man is asked some questions to fill in his landing card.",
           note="开头句去掉原文没有的 last week/airport")

# 5. 电话留言：空 724-5936 是电话号码，学生打字格式不一（容易错判）→ 改成空 Toby，电话号码作为已知信息
patch_pair("bj2016_g95",
    rows=[["Caller's name", B("Toby")], ["Purpose", "A dinner party"], ["Reason", "They won a football game"], ["Place", B("house")],
          ["Guests", "Their friends"], ["Day", B("Friday")], ["Time", B("seven")], ["Phone number", "724-5936"]],
    evidence=["My name's Toby.", "In my house.", "At seven o'clock on Friday evening.", "At seven o'clock on Friday evening."],
    note="电话号码不做空（格式不一易错判），改成空 Toby")

# 6. 父亲节：GLM 只出了 3 个空 → 补第 4 个空 Sunday
patch_pair("bj2016_g14",
    rows=[["Day to celebrate", B("Sunday")], ["Make a meal", B("breakfast")], ["Cooking plan", "Whole family cook together"],
          ["Play games", "Invite friends for a game"], ["Game example", B("football")], ["Read a book", "Spend the afternoon sharing a story"],
          ["Reading ways", "Take turns or act out"], ["Create a gift", B("card")]],
    evidence=["Next Sunday is Father's Day.", "You can make breakfast for dad on that day.",
              "For example, if he loves playing football, you can invite his friends and yours to have a game with him.",
              "Remember, the most important gifts include a kiss and a thank you card."],
    note="原来只有 3 个空，补 Sunday")

# 7. 回答问题：关键词组第一个词必须是原文原词
for qid, kws, note in [
    ("gkqa_rd_18_3", [["learning English", "learn English"], ["life", "experience", "ways"]], "experience 不在原文，改 life 为必答词"),
    ("gkqa_rd_22_3", [["history", "learning about history"], ["helps", "important", "understand today"]], "important 不在原文，改 helps 为必答词"),
]:
    q = by[qid]; q["keywords"] = kws; q["status"] = "ready"; q["review_reasons"] = []; q["verified"] = "人工核对后修订：" + note
    tt = toks(q["text"])
    assert all(in_text(g[0], tt) for g in kws), qid
    print("patched", qid)

# 8. rd_03_3 / rd_05_3：loves 对不上 love 是词干算法的 bug（已修 scoring._stem）；bj2010_g9：Sam 对不上 Sam's（所有格）→ 重新校验
for q in items:
    if q["status"] != "ready" and q["id"] not in ("gkqa_rd_18_3", "gkqa_rd_22_3") and not q["id"].startswith("gk_rt_"):
        tt = toks(q["text"])
        if q["type"] == "gkqa":
            ok = all(in_text(g[0], tt) for g in q["keywords"]) and in_text(q["evidence"], tt)
        else:
            ok = all(ans_in(a, tt) for a in q["answers"]) and all(in_text(e, tt) for e in q["evidence"])
        if ok:
            q["status"] = "ready"; q["review_reasons"] = []; q["verified"] = "重新校验通过（_stem 修正后）"
            print("re-validated", q["id"])
            if q["type"] == "gkrecord":
                rt = by["gk_rt_" + q["asset"]]; rt["status"] = "ready"; rt["review_reasons"] = []; rt["verified"] = q["verified"]

json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
n = {}
for it in items:
    n[(it["type"], it["status"])] = n.get((it["type"], it["status"]), 0) + 1
print("items_gk:", n)
