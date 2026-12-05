# -*- coding: utf-8 -*-
"""把高考“回答问题”里的开放概括题（What can we learn...? / mainly about...?）换成细节题。
原因：开放题按关键词给分，学生概括得对也可能漏关键词 → 错判；DeepSeek 独立判卷也判它们“原文答不出/过宽”。
流程：GLM 重新出一道细节题 → 脚本校验（关键词/依据在原文）→ DeepSeek 独立复核（可答、参考答案对、不过严）→ 通过才写回 items_gk.json。
用法：python regen_gkqa_open.py [--dry] [--only gkqa_rd_30_3,...]
"""
import os, sys, json, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "v2"))
from build_items_gk import QA_PROMPT  # noqa
from build_items_voa import toks, in_text
from build_items_bj import glm_retry
import scoring as S
from verify_items_llm import ds, flags

ROOT = os.path.dirname(HERE)
C = os.path.join(ROOT, "content")
GK = os.path.join(C, "items_gk.json")
OPEN_Q = re.compile(r"\b(learn|mainly|infer|imply|best (title|way|summary)|think of|feel about|can we|lesson|main idea|purpose of the (passage|text))\b", re.I)

PROMPT = """你是北京高考英语“听说机考”的命题老师。高考“回答问题”题型：考生先朗读一篇短文，然后根据短文内容口头回答问题（每题 30 秒）。
下面这篇短文已经有两道题：{others}
请再出【一道】不同的细节题，要求：答案是短文里明确说出来的具体事实（时间 / 地点 / 原因 / 数量 / 人物 / 做了什么 / 怎么做的），**不要**出概括、推断、评价类的题（不要 What can we learn / mainly about / think of / feel）。
只输出 JSON：
{{"question": "英文问句", "ref_answers": ["参考答案（完整句）", "另一种可接受的完整句或短语"], "keywords": [["必答关键词1", "同义替换1"], ["必答关键词2"]], "evidence": "原文依据句（逐字摘抄）", "note": "一句中文：回答时注意的点（≤30 字）"}}
出题要求：keywords 最多 2 组，是“缺一不可”的信息，每组第一个词必须逐字出现在原文里（数字给阿拉伯和英文两种）；只问一个信息点，不要把两个问题塞进一句；用高中难度、简洁的英文；只输出 JSON。
短文：
{text}
{feedback}"""


def is_open(q):
    return bool(OPEN_Q.search(q or ""))


def validate(q, tt):
    errs = []
    kws = [g for g in q.get("keywords", []) if g and g[0]]
    if not q.get("ref_answers") or not q.get("ref_answers")[0]:
        errs.append("ref_answers")
    if not kws:
        errs.append("keywords")
    if len(kws) > 3:
        errs.append("too many keyword groups")
    if is_open(q.get("question", "")):
        errs.append("still open-ended")
    if q.get("evidence") and not in_text(q["evidence"], tt):
        errs.append("evidence not in text")
    for g in kws:
        if not all(in_text(x, tt) for x in g):
            errs.append("keyword not in text: %s" % g)
    return errs, kws


def main():
    args = sys.argv[1:]
    dry = "--dry" in args
    only = args[args.index("--only") + 1].split(",") if "--only" in args else None
    items = json.load(open(GK, encoding="utf-8"))
    by_read = {}
    for it in items:
        if it["type"] == "gkqa":
            by_read.setdefault(it["read_id"], []).append(it)
    targets = [it for it in items if it["type"] == "gkqa" and is_open(it["question"]) and (not only or it["id"] in only)]
    print("open gkqa:", len(targets), "of", sum(1 for i in items if i["type"] == "gkqa"))
    changed, failed = 0, []
    for it in targets:
        tt = toks(it["text"])
        others = [x["question"] for x in by_read[it["read_id"]] if x["id"] != it["id"]]
        others_s = " / ".join(others)
        feedback = ""
        best = None
        for attempt in range(3):
            j = glm_retry(PROMPT.format(others=others_s, text=it["text"], feedback=feedback), temperature=0.4, max_tokens=500)
            errs, kws = validate(j or {}, tt)
            if not errs and j["question"].strip().lower() in [o.strip().lower() for o in others]:
                errs.append("duplicate of sibling question")
            if not errs:
                # DeepSeek 独立复核
                probe = dict(it)
                probe.update({"question": j["question"], "ref_answers": j["ref_answers"], "keywords": kws})
                r = ds(_qa_prompt(probe))
                f = flags(probe, r)
                crit = [m for s, m in f if s == "crit"]
                if crit:
                    errs = ["deepseek: " + "; ".join(crit)[:120]]
                elif f:
                    j["_warn"] = [m for s, m in f]
            if errs:
                feedback = "上一版被审核打回，原因：%s。请换一个信息点重新出题。" % "; ".join(errs)[:160]
                print("  %s attempt %d: %s" % (it["id"], attempt + 1, errs), flush=True)
                continue
            best = j
            break
        if not best:
            failed.append(it["id"])
            continue
        print("  %s: %r -> %r | %s" % (it["id"], it["question"][:50], best["question"][:50], best["ref_answers"][0][:50]), flush=True)
        if not dry:
            it.update({"question": best["question"], "ref_answers": [x for x in best["ref_answers"] if x][:3], "keywords": best["keywords"],
                       "evidence": best.get("evidence", ""), "note": best.get("note", ""), "status": "ready", "regen": "2026-12-03 细节题替换开放概括题"})
            it.pop("review_reasons", None)
            changed += 1
    if not dry:
        json.dump(items, open(GK, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("changed %d, failed %d %s" % (changed, len(failed), failed))
    if failed and not dry:
        mr_p = os.path.join(C, "manual_review.json")
        mr = json.load(open(mr_p, encoding="utf-8"))
        for fid in failed:
            mr.setdefault(fid, "开放概括题，重新出细节题 3 次都没通过独立复核，先下架")
        json.dump(mr, open(mr_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _qa_prompt(it):
    from verify_items_llm import prompt_for
    return prompt_for(it)


if __name__ == "__main__":
    main()
