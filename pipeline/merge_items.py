# -*- coding: utf-8 -*-
"""汇总各来源题目 → content/items.json（只收 ready 的；review 的进 content/items_review.json 等人工核对）。
校验规则（任何一条不过 → review）：
  choice: 3 个选项、answer∈ABC、答案来自试卷（GLM 补答的要人工核对）、音频存在、解析非空
  qa:     参考答案 1~3 个、关键词组非空且每组第一个能在原文找到、音频存在
  retell: 要点 ≥5、导图 3 分支、横线 ≥2、开头句能在原文找到、范文 ≥60 词
  read:   词数 70~170、纯英文
用法：python merge_items.py
"""
import os, re, json, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import scoring as S

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
C = os.path.join(ROOT, "content")
SRC = ["items_bj.json", "items_voa.json", "items_read.json", "items_gk.json", "items_zt.json"]
TYPES = ["choice", "qa", "retell", "read", "gkrecord", "gkretell", "gkqa"]
# 人工核对过、直接放行的题目 id（content/answers_verified.json 的 _ready）：只放行内容类校验，status 不是 ready 的仍然不收
_VJ = os.path.join(C, "answers_verified.json")
READY = set(json.load(open(_VJ, encoding="utf-8")).get("_ready", [])) if os.path.exists(_VJ) else set()
_mr = os.path.join(C, "manual_review.json")
MANUAL_REVIEW = json.load(open(_mr, encoding="utf-8")) if os.path.exists(_mr) else {}
_mf = os.path.join(C, "manual_fixes.json")
MANUAL_FIXES = json.load(open(_mf, encoding="utf-8")) if os.path.exists(_mf) else {}


def toks(s):
    return [re.sub(r"[^a-z0-9']", "", w) for w in re.sub(r"[^a-z0-9' ]", " ", s.lower()).split() if w.strip()]


from build_items_voa import in_text  # 宽松版：实词 60% 能在原文找到即算


def _content(g):
    return [w for x in g for w in S.norm_tokens(x or "") if w not in S._STOP]


def clean_keywords(kws, question=""):
    """只由虚词/代词组成的关键词组（in / at、his / he）不算要点：有实词组时把它们去掉，否则学生答 "Park Road." 会被判半分。
    纯数字组（8365-7391）算实词；全是虚词的（Yes/No 题）原样保留。
    实词全在问题里出现过的组（his / the boy's ← Who will go with the boy?）也去掉。"""
    kws = [g for g in kws if g and any((x or "").strip() for x in g)]
    def has_content(g):
        return bool(_content(g)) or any(ch.isdigit() for x in g for ch in (x or ""))
    if any(has_content(g) for g in kws):
        kws2 = [g for g in kws if has_content(g)]
        if kws2:
            kws = kws2
    try:
        q = {S._stem(w) for w in S.norm_tokens(question or "")}
    except Exception:
        q = set()
    if q:
        kws3 = [g for g in kws if not (_content(g) and all(S._stem(w) in q for w in _content(g)))]
        if kws3:
            kws = kws3
    return kws


def check(it):
    errs = []
    t = it["type"]
    if t not in TYPES:
        return ["type"]
    # 2026-12 全面复核（DeepSeek 独立判卷 + 人工逐题）：content/manual_review.json 里的 id 强制下架，manual_fixes.json 里的字段覆盖
    if it["id"] in MANUAL_REVIEW:
        errs.append("manual-review:" + MANUAL_REVIEW[it["id"]][:60])
    fix = MANUAL_FIXES.get(it["id"])
    if fix:
        for k, v in fix.items():
            if k == "table_labels":  # [[行号, 新行首格文字], ...]
                for ri, lab in v:
                    it["table"]["rows"][ri][0] = lab
            elif k == "point_texts":  # [[要点id, 新文字], ...]
                for pid, txt in v:
                    for p in it["points"]:
                        if str(p["id"]) == str(pid):
                            p["text"] = txt
            else:
                it[k] = v
        it["manual_fix"] = fix.get("note", "fixed")
        it.pop("review_reasons", None)
    if it.get("audio") and not os.path.exists(os.path.join(C, "audio", it["audio"])):
        errs.append("no-audio")
    if t == "choice":
        if len(it.get("options", [])) != 3:
            errs.append("options")
        if it.get("answer") not in ("A", "B", "C"):
            errs.append("answer")
        if it.get("answer_src") not in ("paper", "verified") and not (it.get("answer_src") == "glm" and it.get("verified")):
            errs.append("answer-not-from-paper")  # GLM 出的题必须经过独立复核（verified）才算
        if not it.get("explain"):
            errs.append("explain")
        if not it.get("group"):
            errs.append("group")
    elif t == "qa":
        ra = [x for x in it.get("ref_answers", []) if x.strip()]
        it["keywords"] = clean_keywords(it.get("keywords", []), it.get("question", ""))
        kws = it["keywords"]
        if not ra:
            errs.append("ref_answers")
        if not kws:
            errs.append("keywords")
        tt, ot = set(S.norm_tokens(it.get("text", ""))), set(S.norm_tokens(it.get("correct_option", "")))
        if (tt or ot) and not all(in_text(g[0], tt) or in_text(g[0], ot) for g in kws):
            errs.append("keyword-not-in-text")
    elif t == "retell":
        mm = it.get("mindmap", {})
        nb = sum(1 for b in mm.get("branches", []) for x in b.get("items", []) if x.get("blank"))
        if len(it.get("points", [])) < 5:
            errs.append("points")
        if len(mm.get("branches", [])) != 3:
            errs.append("branches")
        if nb < 2:
            errs.append("blanks")
        if len(toks(it.get("sample", ""))) < 60:
            errs.append("sample")
        tt = set(S.norm_tokens(it.get("text", "")))
        ws = [w for w in S.norm_tokens(it.get("opening", "")) if w not in S._STOP]
        if tt and ws and sum(1 for w in ws if any(S.words_equal(w, t) for t in tt)) / len(ws) < 0.4:
            errs.append("opening-not-in-text")
    elif t == "read":
        nw = len(re.findall(r"[A-Za-z][A-Za-z'’-]*", it.get("text", "")))
        if not 70 <= nw <= 170:
            errs.append("words=%d" % nw)
        if re.search(r"[^\x00-\x7f]", it.get("text", "").replace("’", "'")):
            errs.append("non-ascii")
    elif t == "gkrecord":
        bl = [c for r in it.get("table", {}).get("rows", []) for c in r if isinstance(c, dict) and c.get("blank")]
        if len(bl) != 4 or len(it.get("answers", [])) != 4:
            errs.append("blanks")
        tt = set(S.norm_tokens(it.get("text", "")))
        # 空的答案要在原文里找得到：原词、所有格（Sam / Sam's）、复数都算
        def ans_ok(a):
            for w in S.norm_tokens(a):
                if w in tt or (w + "'s") in tt or (w + "s") in tt or (w + "es") in tt or in_text(w, tt):
                    continue
                return False
            return bool(S.norm_tokens(a))
        if not all(ans_ok(a) for a in it.get("answers", [])):
            errs.append("answer-not-in-text")
        if not os.path.exists(os.path.join(C, "audio", it.get("audio", ""))):
            errs.append("audio")
    elif t == "gkretell":
        pts = it.get("points", [])
        if len(pts) < 6:
            errs.append("points")
        if len(toks(it.get("sample", ""))) < 80:
            errs.append("sample")
        if not os.path.exists(os.path.join(C, "audio", it.get("audio", ""))):
            errs.append("audio")
    elif t == "gkqa":
        it["keywords"] = clean_keywords(it.get("keywords", []), it.get("question", ""))
        kws = it["keywords"]
        if not it.get("ref_answers"):
            errs.append("ref_answers")
        if not kws:
            errs.append("keywords")
        tt = set(S.norm_tokens(it.get("text", "")))
        if tt and not all(in_text(g[0], tt) for g in kws):
            errs.append("keyword-not-in-text")
    if it.get("status") != "ready":
        errs.append("status:" + str(it.get("status")))
    return errs


def main():
    items = []
    for f in SRC:
        p = os.path.join(C, f)
        if os.path.exists(p):
            for it in json.load(open(p, encoding="utf-8")):
                if "type" not in it:  # VOA 题目没写 type：按 id 后缀推（_qa1 → qa，_ch1 → choice）
                    it["type"] = "qa" if re.search(r"_qa\d+$", it["id"]) else ("choice" if re.search(r"_ch\d+$", it["id"]) else "unknown")
                items.append(it)
    ready, review = [], []
    ids = set()
    for it in items:
        if it["id"] in ids:
            continue
        ids.add(it["id"])
        errs = check(it)
        if errs and it["id"] in READY and not any(e.startswith("status:") or e.startswith("manual-review:") for e in errs):
            errs = []
        if errs:
            it["review_reasons"] = errs
            review.append(it)
        else:
            it.pop("review_reasons", None)
            ready.append(it)
    json.dump(ready, open(os.path.join(C, "items.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(review, open(os.path.join(C, "items_review.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ready:", {t: sum(1 for i in ready if i["type"] == t) for t in TYPES}, " review:", len(review))
    from collections import Counter
    print("review reasons:", Counter(e for i in review for e in i["review_reasons"]))


if __name__ == "__main__":
    main()
