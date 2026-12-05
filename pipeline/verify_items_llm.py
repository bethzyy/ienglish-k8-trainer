# -*- coding: utf-8 -*-
"""用独立模型（DeepSeek，不参与过出题）把题库里每道 ready 题盲判一遍。
choice：不给答案让它自己做，再和标准答案比；再问别的选项是否也说得通。
qa/gkqa：能否从原文答出、参考答案对不对、关键词有没有过严（正确答法会漏关键词）/过松（错误答法能命中）。
retell/gkretell：要点是否都能在原文找到、范文有没有原文没有的事实。
gkrecord：每个空的答案是否是原文里对应的词。
read：AI 原创短文语法/难度。
结果缓存到 content/_verify_llm.json（按 id，重跑只补缺的）。
用法：python verify_items_llm.py [--types choice,qa] [--workers 8] [--limit N] [--refresh]
"""
import os, sys, json, time, urllib.request, threading, concurrent.futures, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.join(ROOT, "content")
OUT = os.path.join(C, "_verify_llm.json")
KEY = open(r"C:\D\CAIE_tool\LLM_Configs\deepseek\apikey.txt", encoding="utf-8").read().strip()
URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
SYS = "你是北京中考英语听说机命的命题审题专家，严谨、挑剔，只输出 JSON，不解释。"
lock = threading.Lock()


def ds(prompt, retries=4):
    body = json.dumps({"model": MODEL, "temperature": 0, "max_tokens": 600,
                       "response_format": {"type": "json_object"},
                       "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": prompt}]}).encode()
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode())
            txt = d["choices"][0]["message"]["content"]
            m = re.search(r"\{.*\}", txt, re.S)
            return json.loads(m.group(0) if m else txt)
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    return {"_error": str(last)[:200]}


def prompt_for(it):
    t = it["type"]
    text = it.get("text", "")
    if t == "choice":
        opts = "\n".join("%s. %s" % (L, o) for L, o in zip("ABC", it["options"]))
        return ("下面是一段听力原文和一道三选一的理解题。请只根据原文判断（不要用常识脑补）。\n原文：\n%s\n\n题目：%s\n%s\n\n"
                "输出 JSON：{\"answer\":\"A/B/C\",\"confidence\":0-1,\"other_defensible\":[\"也说得通的其它选项字母\"],"
                "\"unsupported\":[\"原文找不到依据的选项字母\"],\"issue\":\"题目或选项有问题时用中文一句话说明，没有就空串\"}" % (text, it["question"], opts))
    if t in ("qa", "gkqa"):
        kws = "；".join(" / ".join(g) for g in it.get("keywords", []))
        return ("下面是一段听力原文（或短文）、一道听后回答题及其评分标准。北京中考听后回答评分原则：意思对、关键信息全就给满分，短语和完整句子都算对。\n"
                "原文：\n%s\n\n问题：%s\n参考答案：%s\n评分关键词组（每组至少命中一个词，所有组都命中才满分）：%s\n\n"
                "请严格审核，输出 JSON：{\"answerable\":true/false（能否只凭原文明确答出）,\"refs_ok\":true/false（参考答案是否正确）,"
                "\"miss_example\":\"一个正确但会漏掉关键词组的学生答法（没有就空串）,\"fp_example\":\"一个错误却能命中所有关键词组的答法（没有就空串）,"
                "\"issue\":\"其它问题（题目歧义/答案有争议/关键词不合理等）中文一句话，没有就空串\"}" % (text, it["question"], " / ".join(it["ref_answers"]), kws))
    if t in ("retell", "gkretell"):
        pts = "\n".join("%d. %s（同义：%s）" % (p["id"], p["text"], "、".join(p.get("alts", []))) for p in it["points"])
        return ("下面是一段听力独白原文和听后转述题的要点清单与范文。请逐条核对：要点内容是否都能在原文找到依据（中文要点意译即可）；范文是否有原文里没有的事实或与原文矛盾。\n"
                "原文：\n%s\n\n要点：\n%s\n\n开头句：%s\n范文：%s\n\n"
                "输出 JSON：{\"bad_points\":[要点id]，\"sample_errors\":[\"范文里与原文不符/没有依据的内容\"],\"issue\":\"其它问题中文一句话，没有就空串\"}" % (text, pts, it.get("opening", ""), it.get("sample", "")))
    if t == "gkrecord":
        rows = []
        for row in it["table"]["rows"]:
            cells = []
            for c in row:
                cells.append("[空:%s]" % c["answer"] if isinstance(c, dict) and c.get("blank") else str(c))
            rows.append(" | ".join(cells))
        return ("下面是一段听力独白原文和听后记录表格（[空:答案] 是要填的词）。请核对：每个空的答案是否是原文里对应的那个词（听写题，答案必须是原文原词）；"
                "没空的格子内容是否与原文一致；表格本身是否合理。\n原文：\n%s\n\n表格《%s》\n%s\n\n"
                "输出 JSON：{\"wrong_blanks\":[{\"answer\":\"错的空的标准答案\",\"should\":\"应为\",\"why\":\"原因\"}],\"cell_errors\":[\"与原文不符的格子\"],\"issue\":\"其它问题中文一句话，没有就空串\"}" % (text, it["table"].get("title", ""), "\n".join(rows)))
    if t == "read":
        return ("下面是一篇给初三学生朗读的英语短文。请检查语法/拼写错误、事实错误、超出初中难度的地方。\n%s\n\n"
                "输出 JSON：{\"errors\":[\"错误\"],\"issue\":\"其它问题中文一句话，没有就空串\"}" % text)
    return None


def judge(it):
    p = prompt_for(it)
    if not p:
        return {"skip": True}
    r = ds(p)
    r["_model"] = MODEL
    r["_at"] = time.strftime("%m-%d %H:%M")
    if it["type"] == "choice" and "answer" in r:
        r["key"] = it["answer"]
        r["agree"] = (str(r["answer"]).strip().upper()[:1] == it["answer"])
    return r


def flags(it, r):
    """返回 (严重度, 说明) 列表；严重度 crit=必须改 / warn=人工看"""
    t = it["type"]
    f = []
    if r.get("_error"):
        return [("crit", "模型调用失败: " + r["_error"])]
    if t == "choice":
        if not r.get("agree", True):
            f.append(("crit", "独立判卷答案 %s ≠ 标准答案 %s（%s）" % (r.get("answer"), it["answer"], (r.get("issue") or "")[:60])))
        if r.get("other_defensible"):
            f.append(("warn", "其它选项也说得通: %s" % r["other_defensible"]))
        uns = [x for x in (r.get("unsupported") or []) if str(x).strip().upper()[:1] == it["answer"]]
        if uns:
            f.append(("warn", "标准答案的选项原文找不到依据: %s %s" % (uns, (r.get("issue") or "")[:60])))
        if r.get("issue"):
            f.append(("warn", str(r["issue"])[:80]))
        if (r.get("confidence") or 1) < 0.6:
            f.append(("warn", "信心低 %.2f" % r["confidence"]))
    elif t in ("qa", "gkqa"):
        if r.get("answerable") is False:
            f.append(("crit", "原文答不出"))
        if r.get("refs_ok") is False:
            f.append(("crit", "参考答案不对"))
        if r.get("miss_example"):
            f.append(("warn", "正确答法会漏关键词: " + str(r["miss_example"])[:70]))
        if r.get("fp_example"):
            f.append(("warn", "错误答法能命中关键词: " + str(r["fp_example"])[:70]))
        if r.get("issue"):
            f.append(("warn", str(r["issue"])[:80]))
    elif t in ("retell", "gkretell"):
        if r.get("bad_points"):
            f.append(("crit", "要点原文无依据: %s" % r["bad_points"]))
        if r.get("sample_errors"):
            f.append(("crit", "范文与原文不符: %s" % str(r["sample_errors"])[:120]))
        if r.get("issue"):
            f.append(("warn", str(r["issue"])[:80]))
    elif t == "gkrecord":
        if r.get("wrong_blanks"):
            f.append(("crit", "填空答案错: %s" % json.dumps(r["wrong_blanks"], ensure_ascii=False)[:160]))
        if r.get("cell_errors"):
            f.append(("warn", "表格格子与原文不符: %s" % str(r["cell_errors"])[:120]))
        if r.get("issue"):
            f.append(("warn", str(r["issue"])[:80]))
    elif t == "read":
        if r.get("errors"):
            f.append(("warn", "短文错误: %s" % str(r["errors"])[:160]))
        if r.get("issue"):
            f.append(("warn", str(r["issue"])[:80]))
    return f


def main():
    args = sys.argv[1:]
    types = ("choice,qa,retell,gkretell,gkrecord,gkqa,read").split(",")
    if "--types" in args:
        types = args[args.index("--types") + 1].split(",")
    workers = int(args[args.index("--workers") + 1]) if "--workers" in args else 8
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    items = [it for it in json.load(open(os.path.join(C, "items.json"), encoding="utf-8")) if it["type"] in types]
    if limit:
        items = items[:limit]
    cache = json.load(open(OUT, encoding="utf-8")) if (os.path.exists(OUT) and "--refresh" not in args) else {}
    if "--changed" in args:  # 只重判带这些标记的题（ASR 修正 / 人工修订 / 重新出题）
        marks = tuple(args[args.index("--changed") + 1].split(","))
        todo = [it for it in items if any(m in it for m in marks) or it["id"] not in cache or cache[it["id"]].get("_error")]
    else:
        todo = [it for it in items if it["id"] not in cache or cache[it["id"]].get("_error")]
    print("items %d, cached %d, to judge %d" % (len(items), len(items) - len(todo), len(todo)), flush=True)
    t0 = time.time()
    done = [0]
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(judge, it): it for it in todo}
        for fu in concurrent.futures.as_completed(futs):
            it = futs[fu]
            r = fu.result()
            with lock:
                cache[it["id"]] = r
                done[0] += 1
                if done[0] % 50 == 0:
                    json.dump(cache, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
                    print("  %d/%d  %.0fs" % (done[0], len(todo), time.time() - t0), flush=True)
    json.dump(cache, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    # 汇总
    crit, warn = {}, {}
    for it in items:
        r = cache.get(it["id"])
        if not r:
            continue
        for sev, msg in flags(it, r):
            (crit if sev == "crit" else warn).setdefault(it["id"], []).append(msg)
    print("DONE %d items in %.0fs | crit: %d  warn: %d" % (len(items), time.time() - t0, len(crit), len(warn)))
    json.dump({"crit": crit, "warn": warn}, open(os.path.join(C, "_verify_flags.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for iid, ms in list(crit.items())[:60]:
        print("CRIT", iid, "|", " || ".join(ms)[:200])


if __name__ == "__main__":
    main()
