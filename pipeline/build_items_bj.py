# -*- coding: utf-8 -*-
"""从北京中考听力真题（已切分的对话/独白 + 题目结构）生成训练题：
  - 听后选择（原题，补解析）           - 听后回答（原 WH 问题改成开放题，参考答案 + 关键词）
  - 听后转述（独白：导图 + 要点 + 开头句 + 范文）  - 朗读（独白原文，真人原声）
GLM 起草 + 脚本校验（关键词/要点必须在原文中找得到；缺答案的年份由 GLM 据录音补答并标 review）。
用法：python build_items_bj.py [--year 2009] [--force]
输出：content/items_bj.json
"""
import os, sys, json, re, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import scoring as S
from build_items_voa import glm, toks, in_text

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
ASSETS = os.path.join(ROOT, "content", "assets_bj.json")
PAPERS = os.path.join(ROOT, "content", "papers_bj.json")
OUT = os.path.join(ROOT, "content", "items_bj.json")
_VER = os.path.join(ROOT, "content", "answers_verified.json")
_VJ = json.load(open(_VER, encoding="utf-8")) if os.path.exists(_VER) else {}  # 人工核对过的答案（原网页缺）
VERIFIED = {k: v for k, v in _VJ.items() if not k.startswith("_")}
QOVERRIDE = _VJ.get("_questions", {})  # 题目文字修正
READY = set(_VJ.get("_ready", []))  # 人工核对过、直接放行的题目 id（脚本校验过严时用：如证据句被 GLM 改写）


def clean_text(t):
    t = re.sub(r"\s+([,.?!])", r"\1", t)
    t = re.sub(r"\s+-\s+", "-", t)
    t = re.sub(r"^([a-z])", lambda m: m.group(1).upper(), t)
    t = re.sub(r"(?<=[.!?])\s+([a-z])", lambda m: m.group(1).upper(), t)
    return t.strip()


def parse_json(out):
    m = re.search(r"\{.*\}|\[.*\]", out, re.S)
    return json.loads(m.group(0)) if m else None


def overlap(phrase, text_toks):
    """短语里的实词有多大比例能在原文里找到（忽略 a/the/is 等虚词）"""
    ws = [w for w in toks(phrase) if w not in S._STOP and len(w) > 1]
    return sum(1 for w in ws if w in text_toks) / len(ws) if ws else 0.0


def glm_retry(prompt, temperature=0.3, max_tokens=1500):
    for _ in range(3):
        try:
            j = parse_json(glm([{"role": "user", "content": prompt}], temperature=temperature, max_tokens=max_tokens))
            if j is not None:
                return j
        except Exception as e:
            print("   glm retry:", str(e)[:80])
            time.sleep(2)
    return None


Q_PROMPT = """这是北京中考英语听力真题的一段对话/独白的录音原文（历年真题，答案{ansstate}）和题目。
录音原文：
{text}
题目 {n}：{q}
选项：{opts}
{ansline}
请只输出 JSON：
{{
 "answer": "字母",
 "explain": "一句中文解析（≤40 字，说明原文哪句话是依据）",
 "evidence": "原文中作为依据的一句（逐字摘抄）",
 "ref_answers": ["把正确选项改写成 2~3 个自然、完整的口头回答（英文短语或短句，2~8 个词）"],
 "keywords": [["必答关键词1", "同义替换1", "数字的另一种读法"], ["必答关键词2"]],
 "note": "一句中文：口头回答时要注意的时态/人称/介词（≤30 字）"
}}
要求：answer 必须是从原文能听出来的；keywords 是“缺一不可”的信息组，每组第一个词必须逐字出现在原文或正确选项里；只输出 JSON。"""

RETELL_PROMPT = """你是北京中考英语“听后转述”的命题老师。下面是一段真题{kind}的录音原文（{dur} 秒）。请为它出一道转述题，只输出 JSON：
{{
 "topic": "中文话题（≤6 字）",
 "mindmap": {{"center": "中心词（英文，1~3 词）", "branches": [
   {{"title": "分支标题（英文 1~3 词）", "items": [{{"text": "要点（英文短句/短语，≤10 词）"}}, {{"blank": true, "answer": "横线处的答案（原文中的词）", "hint": "横线前的提示词（英文）"}}]}},
   ... 共 3 个分支，每个分支 2~3 项，全图共 3 个横线（blank），其余为给定文字 ...
 ]}},
 "points": [{{"id": 1, "text": "中文要点描述（≤15 字）", "alts": ["原文对应英文关键词 2~3 个（任一命中即算对）"]}}, ... 共 6~8 个要点，覆盖全文 ...],
 "opening": "开头句（英文 1 句，描述情景或主题，关键词必须来自原文）",
 "sample": "参考范文（英文，100~130 词，用自己的话连贯转述，初中词汇，用一般过去时或一般现在时与原文一致）"
}}
原文：
{text}
要求：alts 里的词必须逐字出现在原文（大小写不敏感）；points 按顺序覆盖全文主要信息；只输出 JSON。"""
DIALOGUE_LINE = "对话（两个人）"


def main():
    args = sys.argv[1:]
    only = args[args.index("--year") + 1] if "--year" in args else None
    if only:
        only = int(only)
    force = "--force" in args
    assets = json.load(open(ASSETS, encoding="utf-8"))
    papers = {int(p["year"]): p for p in json.load(open(PAPERS, encoding="utf-8"))}
    items = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else []
    # --force 只重做本次涉及的题组，别的年份/题组的题保留
    todo = {a["id"] for a in assets if (not only or a["year"] == only)}
    if force:
        items = [it for it in items if it.get("group") not in todo]
    done = {it["group"] for it in items}
    for a in assets:
        year = a["year"]
        if only and year != only:
            continue
        if a["id"] in done and not force:
            continue
        p = papers[year]
        grp = next((g for g in p["groups"] if g["qnums"] == a["qnums"]), None)
        if not grp and a["qnums"][0] >= 90:  # 合成组：记录关键信息的对话，没有选择题
            grp = {"qnums": a["qnums"], "kind": a.get("group_kind", "dialogue"), "questions": []}
        if not grp:
            print("no paper group for", a["id"]); continue
        text = clean_text(a["text"])
        text_toks = toks(text)
        for q in grp["questions"]:
            q["q"] = QOVERRIDE.get(str(year), {}).get(str(q["num"])) or q["q"]  # 人工修正过的题目文字
            ans = q.get("answer") or VERIFIED.get(str(year), {}).get(str(q["num"]))
            src = "paper" if q.get("answer") else ("verified" if ans else "glm")
            prompt = Q_PROMPT.format(text=text, n=q["num"], q=q["q"], opts=" / ".join("%s. %s" % ("ABC"[i], o) for i, o in enumerate(q["options"])),
                                     ansstate="已知" if ans else "缺失",
                                     ansline=("已知正确答案：%s" % ans) if ans else "答案缺失，请根据原文判断。")
            j = glm_retry(prompt)
            if not j:
                print("  !! glm failed", a["id"], q["num"]); continue
            g_ans = (j.get("answer") or "").strip().upper()[:1]
            final = ans or (g_ans if isinstance(g_ans, str) and g_ans in ("A", "B", "C") else None)
            if ans and g_ans in ("A", "B", "C") and g_ans != ans:
                print("  !! %s Q%d GLM 答案 %s 与已知答案 %s 不一致" % (a["id"], q["num"], g_ans, ans), flush=True)
            opt_toks = toks(q["options"]["ABC".index(final)]) if final else []
            kws = [g for g in j.get("keywords", []) if g and g[0]]
            if final and re.search(r"mainly|main idea", q["q"], re.I):
                # 主旨题：把正确选项整体作为关键词组，再带上 GLM 给的同义说法（只留选项里有的词）
                opt = q["options"]["ABC".index(final)]
                kws = [[opt] + [x for g in j.get("keywords", []) for x in g if x.lower() != opt.lower() and in_text(x, opt_toks)]]
            ok = bool(final) and in_text(j.get("evidence", ""), text_toks) and all(in_text(g[0], text_toks) or in_text(g[0], opt_toks) for g in kws)
            cid, qid = "bj%s_q%d" % (year, q["num"]), "bj%s_qa%d" % (year, q["num"])
            status = "ready" if ((ok and ans) or cid in READY or qid in READY) else "review"
            common = {"group": a["id"], "asset": a["id"], "audio": os.path.basename(a["file"]), "text": text, "year": year,
                      "source": "%s年北京中考英语听力真题" % year, "question": q["q"]}
            items.append(dict(common, id=cid, type="choice", options=q["options"], answer=final, answer_src=src,
                              explain=j.get("explain", ""), evidence=j.get("evidence", ""), skill=q.get("skill", "detail"), status=status))
            items.append(dict(common, id=qid, type="qa", ref_answers=[x for x in j.get("ref_answers", []) if x][:3],
                              keywords=kws, note=j.get("note", ""), evidence=j.get("evidence", ""),
                              correct_option=q["options"]["ABC".index(final)] if final else "", status=status))
            print("  %s Q%d ans=%s(%s) %s  kw=%s" % (a["id"], q["num"], final, src, status, [g[:2] for g in kws]), flush=True)
        # 独白、“记录关键信息”的表格题对话（qnums ≥ 90 的合成组）：转述 + 朗读
        if (a.get("group_kind") == "monologue" or a["qnums"][0] >= 90) and a["duration"] >= 30 and len(toks(text)) >= 40:
            j = glm_retry(RETELL_PROMPT.format(text=text, dur=a["duration"], kind="对话（两个人，转述时用第三人称描述双方，开头句描述情景）" if a["qnums"][0] >= 90 or a.get("group_kind") == "dialogue" else "独白"), temperature=0.4, max_tokens=2500)
            if j:
                pts = []
                for pt in j.get("points", []):
                    alts = [x for x in pt.get("alts", []) if in_text(x, text_toks)]
                    if alts:
                        pts.append({"id": len(pts) + 1, "text": pt["text"], "alts": alts})
                mm = j.get("mindmap", {})
                # 横线答案必须在原文中
                for b in mm.get("branches", []):
                    for it in b.get("items", []):
                        if it.get("blank") and not in_text(it.get("answer", ""), text_toks):
                            it["blank"] = False; it["text"] = it.get("answer", "")
                nblank = sum(1 for b in mm.get("branches", []) for it in b.get("items", []) if it.get("blank"))
                ok = len(pts) >= 5 and len(mm.get("branches", [])) == 3 and nblank >= 2 and overlap(j.get("opening", ""), text_toks) >= 0.4
                rtid = "bj%s_rt%d" % (year, a["qnums"][0])
                items.append({"id": rtid, "type": "retell", "group": a["id"], "asset": a["id"], "audio": os.path.basename(a["file"]),
                              "text": text, "year": year, "source": "%s年北京中考英语听力真题独白" % year, "topic": j.get("topic", ""),
                              "mindmap": mm, "points": pts, "opening": j.get("opening", ""), "sample": j.get("sample", ""), "duration": a["duration"],
                              "status": "ready" if (ok or rtid in READY) else "review"})
                print("  %s retell: points=%d blanks=%d %s" % (a["id"], len(pts), nblank, "ready" if ok else "review"), flush=True)
            nw = len(re.findall(r"[A-Za-z][A-Za-z'’-]*", text))
            if 70 <= nw <= 170:
                items.append({"id": "bj%s_rd%d" % (year, a["qnums"][0]), "type": "read", "group": a["id"], "asset": a["id"], "audio": os.path.basename(a["file"]),
                              "text": text, "words": nw, "year": year, "topic": j.get("topic", "") if j else "", "source": "%s年北京中考英语听力真题独白（真人原声）" % year, "status": "ready"})
        json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("items:", len(items))


if __name__ == "__main__":
    main()
