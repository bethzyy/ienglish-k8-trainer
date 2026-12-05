# -*- coding: utf-8 -*-
"""北京高考英语听说机考题型内容（“兼顾高考”部分）：
  - 听后记录 gkrecord：信息型对话/独白 → 表格（4 个空，答案为原文原词）+ 依据句
  - 听后转述 gkretell：同一份表格 → 转述要点（每行一条）+ 开头句 + 范文（先表格信息再补充细节）
  - 回答问题 gkqa：朗读短文（items_read.json）→ 3 个口头问题（2 细节 + 1 概括/推断），参考答案 + 关键词
GLM 起草 + 脚本校验（空的答案、关键词必须在原文里找得到）。不合格的 status=review。
用法：python build_items_gk.py [--only bj2009_g98,...] [--force]
输出：content/items_gk.json
"""
import os, sys, json, re, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import scoring as S
from build_items_voa import glm, toks, in_text
from build_items_bj import glm_retry, clean_text, overlap

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
C = os.path.join(ROOT, "content")
ASSETS = os.path.join(C, "assets_bj.json")
READS = os.path.join(C, "items_read.json")
OUT = os.path.join(C, "items_gk.json")

# 听后记录的素材：有明确关键信息（人名/时间/地点/数量/物品）的对话或独白
RECORD_SRC = ["bj2009_g98", "bj2010_g95", "bj2010_g9", "bj2010_g14", "bj2012_g95", "bj2012_g9", "bj2012_g14",
              "bj2013_g95", "bj2013_g9", "bj2013_g11", "bj2014_g96", "bj2014_g11", "bj2014_g14", "bj2015_g95",
              "bj2015_g10", "bj2016_g95", "bj2016_g10", "bj2016_g14", "bj2015_g12", "bj2016_g12"]

RECORD_PROMPT = """你是北京高考英语“听说机考”的命题老师。下面是一段对话/独白的录音原文（约 {dur} 秒，真人录音）。请按“听后记录”题型出题：考生先看表格 1 分钟，听两遍后填出 4 个空。只输出 JSON：
{{
 "topic": "中文话题（≤6 字）",
 "title": "表格标题（英文，2~6 词）",
 "header": ["第一列标题（英文）", "第二列标题（英文）"],
 "rows": [["行标签（英文，≤4 词）", "信息（英文，≤6 词，来自原文）"], ... 共 8 行，其中 4 行的第二格写成 {{"blank": true, "answer": "原文里的 1 个单词或数字"}}],
 "evidence": ["空 1 在原文里的依据句（逐字摘抄）", "空 2 ...", "空 3 ...", "空 4 ..."],
 "opening": "转述开头句（英文 1 句，交代情景，关键词来自原文）",
 "sample": "转述参考范文（英文 110~140 词，第三人称，先用完整句子把表格信息全部说出来，再补充至少 3 条表格之外的原文细节）"
}}
出题要求：
1. 4 个空的 answer 必须是原文里逐字出现的 1 个英文单词或数字（人名、星期、时间、地点、数量、物品等），拼写确定、不生僻；4 个空分散在表格的不同位置（不要连续 4 行都是空）。
2. 非空格子的信息也必须来自原文；表格行按原文叙述顺序排列。
3. 转述范文不要照抄原文句子。
原文：
{text}
只输出 JSON。"""

QA_PROMPT = """你是北京高考英语“听说机考”的命题老师。高考“回答问题”题型：考生先朗读一篇短文，然后根据短文内容口头回答 3 个问题（每题 30 秒）。
下面是一篇短文（{nw} 词）。请出 3 个问题：第 1、2 题考细节，第 3 题考概括或推断（如 What is the passage mainly about? / What can we learn from the passage?）。只输出 JSON：
{{"questions": [
  {{"question": "英文问句", "ref_answers": ["参考答案（完整句）", "另一种可接受的完整句"], "keywords": [["必答关键词1", "同义替换1"], ["必答关键词2"]], "evidence": "原文依据句（逐字摘抄）", "note": "一句中文：回答时注意的点（≤30 字）"}},
  ... 共 3 个
]}}
出题要求：答案必须能从短文里直接找到或概括出来；keywords 是“缺一不可”的信息组，每组第一个词必须逐字出现在原文里（数字给阿拉伯和英文两种）；问题用高中难度、简洁的英文；只输出 JSON。
短文：
{text}"""


def blanks_of(rows):
    out = []
    for r in rows:
        for cell in r:
            if isinstance(cell, dict) and cell.get("blank"):
                out.append(cell)
    return out


def ans_in(answer, tt):
    """答案（原词）是否在原文里：单词本身、所有格（Sam / Sam's）、复数都算。"""
    if not answer.strip():
        return False
    for w in S.norm_tokens(answer):
        if w in tt or (w + "'s") in tt or (w + "s") in tt or (w + "es") in tt:
            continue
        if in_text(w, tt):
            continue
        return False
    return True


def main():
    args = sys.argv[1:]
    force = "--force" in args
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else None
    items = json.load(open(OUT, encoding="utf-8")) if (os.path.exists(OUT) and not force) else []
    if force and only and os.path.exists(OUT):  # --force 只重做 --only 指定的素材，其余保留
        items = [it for it in json.load(open(OUT, encoding="utf-8")) if not any(("_" + o) in it["id"] for o in only)]
    done = {it["id"] for it in items}
    assets = {a["id"]: a for a in json.load(open(ASSETS, encoding="utf-8"))}
    for aid in RECORD_SRC:
        a = assets.get(aid)
        if not a or ("gk_rec_" + aid) in done or (only and aid not in only):
            continue
        text = clean_text(a["text"])
        tt = toks(text)
        j = glm_retry(RECORD_PROMPT.format(text=text, dur=int(a["duration"])), temperature=0.3, max_tokens=2000)
        if not j:
            print("  !! glm failed", aid); continue
        rows = j.get("rows", [])
        bl = blanks_of(rows)
        errs = []
        if len(bl) != 4:
            errs.append("blanks=%d" % len(bl))
        if len(rows) < 6:
            errs.append("rows=%d" % len(rows))
        for b in bl:
            if not ans_in(b.get("answer", ""), tt):
                errs.append("answer-not-in-text:" + b.get("answer", ""))
            if len(b.get("answer", "").split()) > 2:
                errs.append("answer-too-long:" + b.get("answer", ""))
        # 非空格子的信息也要能在原文找到（一半以上的实词）
        for r in rows:
            if isinstance(r[1], str) and overlap(r[1], tt) < 0.5:
                errs.append("cell-not-in-text:" + r[1])
        sample_toks = re.findall(r"[A-Za-z][A-Za-z'’-]*", j.get("sample", ""))
        if len(sample_toks) < 90:
            errs.append("sample=%d" % len(sample_toks))
        if j.get("opening") and overlap(j["opening"], tt) < 0.4:
            errs.append("opening-not-in-text")
        status = "ready" if not errs else "review"
        table = {"title": j.get("title", ""), "header": j.get("header", ["", ""]), "rows": rows}
        common = {"asset": aid, "audio": os.path.basename(a["file"]), "text": text, "year": a.get("year"),
                  "source": "%s年北京中考英语听力真题" % a.get("year"), "topic": j.get("topic", ""), "table": table}
        items.append(dict(common, id="gk_rec_" + aid, type="gkrecord", answers=[b.get("answer", "") for b in bl],
                          evidence=j.get("evidence", []), status=status, review_reasons=errs))
        # 转述要点：表格每一行一条（含 4 个空的答案）
        pts = []
        for r in rows:
            label, val = r[0], (r[1] if isinstance(r[1], str) else r[1].get("answer", ""))
            pts.append({"id": len(pts) + 1, "text": "%s: %s" % (label, val), "alts": [val]})
        if j.get("opening") and sample_toks:
            items.append(dict(common, id="gk_rt_" + aid, type="gkretell", points=pts, opening=j.get("opening", ""),
                              sample=j.get("sample", ""), duration=a["duration"], status=status, review_reasons=errs))
        print("  %s record: blanks=%d rows=%d %s %s" % (aid, len(bl), len(rows), status, ",".join(errs)[:120]), flush=True)
        json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # 回答问题：每篇朗读短文 3 问
    reads = json.load(open(READS, encoding="utf-8"))
    for rd in reads:
        if ("gkqa_" + rd["id"] + "_3") in done or (only and rd["id"] not in only):
            continue
        text = rd["text"]
        tt = toks(text)
        nw = len(re.findall(r"[A-Za-z][A-Za-z'’-]*", text))
        j = glm_retry(QA_PROMPT.format(text=text, nw=nw), temperature=0.3, max_tokens=1800)
        qs = (j or {}).get("questions", [])
        if len(qs) != 3:
            print("  !! glm failed", rd["id"], len(qs)); continue
        for n, q in enumerate(qs, 1):
            kws = [g for g in q.get("keywords", []) if g and g[0]]
            ok = bool(q.get("ref_answers")) and all(in_text(g[0], tt) for g in kws) and in_text(q.get("evidence", ""), tt)
            errs = [] if ok else ["keywords/evidence-not-in-text"]
            items.append({"id": "gkqa_%s_%d" % (rd["id"], n), "type": "gkqa", "read_id": rd["id"], "text": text, "topic": rd.get("topic", ""),
                          "source": rd.get("source", ""), "words": nw, "question": q["question"], "ref_answers": [x for x in q.get("ref_answers", []) if x][:3],
                          "keywords": kws, "note": q.get("note", ""), "evidence": q.get("evidence", ""),
                          "status": "ready" if ok else "review", "review_reasons": errs})
        print("  %s qa: %d questions %s" % (rd["id"], len(qs), "ok" if all(x["status"] == "ready" for x in items[-3:]) else "review"), flush=True)
        json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    items.sort(key=lambda x: x["id"])
    json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n = {}
    for it in items:
        n[(it["type"], it["status"])] = n.get((it["type"], it["status"]), 0) + 1
    print("items_gk:", n)


if __name__ == "__main__":
    main()
