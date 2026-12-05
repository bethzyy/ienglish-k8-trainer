# -*- coding: utf-8 -*-
"""从 VOA 对话片段（content/assets_voa.json）生成听后回答 / 听后选择题目（GLM 起草 + 脚本校验）。
用法：python build_items_voa.py [--limit N] [--force]
输出：content/items_voa.json（status: ready / review）
"""
import os, sys, json, re, random, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import scoring as S

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
ASSETS = os.path.join(ROOT, "content", "assets_voa.json")
OUT = os.path.join(ROOT, "content", "items_voa.json")
GLM = {
    "url": "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions",
    "key": open(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt", encoding="utf-8").read().strip(),
    "model": "glm-5.4",
}
import urllib.request


def glm(messages, temperature=0.3, max_tokens=1500, timeout=60):
    body = json.dumps({"model": GLM["model"], "messages": messages, "temperature": temperature, "max_tokens": max_tokens}).encode()
    req = urllib.request.Request(GLM["url"], data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + GLM["key"]})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())["choices"][0]["message"]["content"].strip()


# 元问题（问语法/词语/节目本身，不是听力理解题）→ 不放行
META = re.compile(r"\b(tense|grammar|example of|kind of word|what word|in this lesson|sentence use|conditional sentence|which word)\b", re.I)


def toks(s):
    return set(S.norm_tokens(s))


def in_text(phrase, text_toks):
    """短语是否出现在原文（每个内容词都能在原文找到，或词干相同）。"""
    ws = [w for w in S.norm_tokens(phrase) if w not in S._STOP]
    if not ws:
        return True
    hit = sum(1 for w in ws if any(S.words_equal(w, t) for t in text_toks))
    return hit >= max(1, int(round(0.6 * len(ws))))


PROMPT_HEAD_ZT = "下面是一段中考英语听力真题的录音原文（真人朗读，{kind}）。"
PROMPT_HEAD_VOA = "下面是一段真实对话（美国之音英语教学节目，真人录音）。"

PROMPT = """你是北京中考英语听说机考的命题老师。{head}
原文：
{text}

请按北京中考“听后回答”和“听后选择”的出题风格，各出 {nq} 道题，只输出 JSON，不要解释：
{{
 "qa": [
   {{"question": "英文问句（What/When/Where/Why/How often/Who...，针对对话中的明确信息）",
     "ref_answers": ["参考答案1（短语或短句，2~6 个词）", "参考答案2（另一种可接受说法）"],
     "keywords": [["必答关键词1", "同义替换1"], ["必答关键词2"]],
     "note": "中文一句：回答时要注意的时态/人称/介词",
     "answer_in_text": "原文中对应的那句话（逐字摘抄）"}}
 ],
 "choice": [
   {{"question": "英文题干",
     "options": ["A 选项", "B 选项", "C 选项"],
     "answer": "A",
     "explain": "中文一句解析：为什么选它，原文依据",
     "skill": "detail 或 main 或 inference",
     "evidence": "原文依据（逐字摘抄）"}}
 ]
}}
出题要求：
1. 问题必须能从对话里直接听出答案，答案 3~5 个词；keywords 是“缺一不可”的关键信息组，每组是一个必答词 + 它的同义替换（识别时可能出现的变体，如 twice / two times；数字给英文和阿拉伯数字两种）。
2. 听后选择三选一，干扰项要像真题（时间/地点/人名互换，或对话里提到但不是答案），answer 是字母。第 2 题尽量考主旨或推断（What can we learn... / Why does...）。
3. 选项和答案用简单英文，初中生能懂；不要出需要看图才能答的题；不要出说话人性别/身份不明确的 Who 题。选项里不要写 "He/She"，说不清性别就用 "The speaker"。
4. answer_in_text / evidence 必须是原文逐字摘抄的一句，用于校验。"""


VERIFY_PROMPT = """听下面这段对话的原文，回答一道听力理解题。只输出 JSON：{{"answer": "字母", "why": "一句话依据"}}
对话原文：
{text}
题目：{q}
选项：{opts}"""


def verify_choice(text, q, opts, ans):
    """独立复核：不给答案，让模型重新做一遍题；和命题答案一致才算 ready（防止题目本身出得有歧义或答案错）"""
    for attempt in range(2):
        try:
            out = glm([{"role": "user", "content": VERIFY_PROMPT.format(text=text, q=q, opts=" / ".join("%s. %s" % ("ABC"[i], o) for i, o in enumerate(opts)))}], temperature=0.0, max_tokens=200)
            j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
            return (j.get("answer") or "").strip().upper()[:1] == ans, j.get("why", "")
        except Exception as e:
            err = str(e)[:80]
    return False, "verify failed: " + err


def process(a):
    """一个片段出一组题；返回 (新题目列表, 统计, 日志行)。独立复核用线程池并行（默认 4 路，--workers N 可调）。"""
    mono = a.get("kind") == "monologue"
    if a.get("caption_coverage", 1) < 0.6 or (not mono and len(a.get("speakers", [])) < 2):
        return [], (0, 0, 1), None
    text_toks = toks(a["text"])
    head = (PROMPT_HEAD_ZT.format(kind="独白" if mono else "对话") if a.get("source", "").find("中考") >= 0 else PROMPT_HEAD_VOA)
    j = None
    for attempt in range(2):
        try:
            out = glm([{"role": "user", "content": PROMPT.format(head=head, text=a["text"], nq=2)}])
            j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
            break
        except Exception as e:
            print("  glm error", a["id"], str(e)[:80], flush=True)
            j = None
    if not j:
        return [], (0, 0, 0), None
    new, n_ok, n_rev, qa_ids, ch = [], 0, 0, [], []
    for k, q in enumerate(j.get("qa", []), 1):
        iid = "%s_qa%d" % (a["id"], k)
        ok = bool(q.get("question")) and not META.search(q["question"]) and in_text(q.get("answer_in_text", ""), text_toks) and all(in_text(g[0], text_toks) for g in q.get("keywords", []) if g)
        it = {"id": iid, "type": "qa", "group": a["id"], "asset": a["id"], "audio": os.path.basename(a["file"]), "text": a["text"], "topic": a.get("topic", ""),
              "source": a["source"], "question": q["question"], "ref_answers": q.get("ref_answers", []), "keywords": q.get("keywords", []),
              "note": q.get("note", ""), "evidence": q.get("answer_in_text", ""), "status": "ready" if ok else "review"}
        new.append(it); qa_ids.append(iid)
        n_ok += ok; n_rev += (not ok)
    for k, q in enumerate(j.get("choice", []), 1):
        opts = [re.sub(r"^[A-Da-d][.)]\s*", "", o).strip() for o in q.get("options", [])]  # GLM 偶尔带 "A." 前缀，去掉（答案字母按位置算）
        opts = [re.sub(r"\b[Hh]e/[Ss]he\b", "The speaker", o) for o in opts]  # 不写 He/She，学生看着别扭
        if len(opts) != 3:
            continue
        ans = (q.get("answer") or "A").strip().upper()[:1]
        idx = "ABC".index(ans) if ans in "ABC" else 0
        # 校验：正确选项的关键内容要能在原文依据里找到
        ok = in_text(opts[idx], toks(q.get("evidence", "")) | text_toks) and in_text(q.get("evidence", ""), text_toks)
        agree, why = verify_choice(a["text"], q["question"], opts, ans)
        if not agree:
            print("  !! 独立复核不一致 %s_ch%d: 命题 %s，复核说 %s" % (a["id"], k, ans, why), flush=True)
        ok = ok and agree and not META.search(q["question"])
        order = list(range(3)); random.shuffle(order)
        new_opts = [opts[o] for o in order]; new_ans = "ABC"[order.index(idx)]
        it = {"id": "%s_ch%d" % (a["id"], k), "type": "choice", "asset": a["id"], "group": a["id"], "audio": os.path.basename(a["file"]), "text": a["text"],
              "topic": a.get("topic", ""), "source": a["source"], "question": q["question"], "options": new_opts, "answer": new_ans,
              "explain": q.get("explain", ""), "skill": q.get("skill", "detail"), "evidence": q.get("evidence", ""), "answer_src": "glm",
              "verified": agree, "status": "ready" if ok else "review"}
        new.append(it); ch.append(it["id"])
        n_ok += ok; n_rev += (not ok)
    return new, (n_ok, n_rev, 0), "%s -> qa %d, choice %d  (%s)" % (a["id"], len(qa_ids), len(ch), a["text"][:70])


def main():
    global ASSETS, OUT
    args = sys.argv[1:]
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else 999
    workers = int(args[args.index("--workers") + 1]) if "--workers" in args else 4
    force = "--force" in args
    if "--assets" in args:  # 真题片段用 content/assets_zt.json → items_zt.json
        ASSETS = os.path.join(ROOT, "content", args[args.index("--assets") + 1])
        OUT = os.path.join(ROOT, "content", args[args.index("--out") + 1]) if "--out" in args else ASSETS.replace("assets_", "items_").replace(".json", ".json")
    from concurrent.futures import ThreadPoolExecutor, as_completed
    assets = json.load(open(ASSETS, encoding="utf-8"))
    done = {}
    if os.path.exists(OUT):
        for it in json.load(open(OUT, encoding="utf-8")):
            done[it["asset"]] = True
    items = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else []
    if force:  # 只重做本次涉及的片段，别的保留
        items = [it for it in items if it["asset"] not in {a["id"] for a in assets}]
        done = {}
    todo = [a for a in assets if not (a["id"] in done and not force)]
    if limit < len(todo):
        todo = todo[:limit]
    n_ok = n_rev = n_skip = 0
    # 按顺序提交，完成一个就落盘一个（中途断了也能接着跑）
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(process, a): a for a in todo}
        for n, f in enumerate(as_completed(futs), 1):
            a = futs[f]
            try:
                new, (ok, rev, skip), log = f.result()
            except Exception as e:
                print("  worker error", a["id"], str(e)[:100], flush=True)
                continue
            n_ok += ok; n_rev += rev; n_skip += skip
            if log:
                print("[%d/%d] %s" % (n, len(todo), log), flush=True)
            if new:
                items.extend(new)
                json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("done: ready-ish %d, review %d, skipped assets %d, total items %d" % (n_ok, n_rev, n_skip, len(items)))


if __name__ == "__main__":
    main()
