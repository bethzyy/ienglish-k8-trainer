# -*- coding: utf-8 -*-
"""ASR 原文错听修正：whisper 转写的听力原文里有明显的识别错误（food salad→fruit salad、o 'clock、flacks→flats、Marcia/Marsha 前后不一），
学生看“原文”时会看到错词，关键词也可能跟着错。做法：DeepSeek 逐篇找明显错误 → 人工过目（--dry 打印）→ 同一篇素材的所有题
（原文/选项/参考答案/关键词/解析/要点/范文/表格）同步替换 → 重新校验关键词在原文 → 写回源文件 → merge。
用法：python fix_asr_text.py --dry           # 只列出建议
      python fix_asr_text.py --apply         # 套用 content/_asr_fixes.json 里没被删掉的条目
"""
import os, sys, json, re, time, threading, concurrent.futures

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
C = os.path.join(ROOT, "content")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "v2"))
from verify_items_llm import ds
from build_items_voa import in_text, toks

SRC = ["items_zt.json", "items_bj.json", "items_voa.json", "items_gk.json"]
FIXES = os.path.join(C, "_asr_fixes.json")
SKIP_PREFIX = ("rd_",)  # AI 原创短文不是 ASR

PROMPT = """下面是一段英语听力录音的语音识别转写（whisper）。请找出其中明显的识别错误并给出修正。只输出 JSON：
{"fixes": [{"from": "原文片段（逐字，含大小写和空格）", "to": "修正后的片段", "why": "中文说明≤20字"}]}
规则：
1. 只改明显的识别错误：听错的词（food salad→fruit salad、flacks→flats、read mimes→read minds）、断词和空格错误（o 'clock→o'clock、P.E.And→P.E. And、al ot→a lot）、同一个人名前后拼写不一致（Marcia/Marsha 统一成原文里出现更多的那个）、明显的漏空格/粘连。
2. 不要改语法、口语表达、语气词、重复、用词风格，不要"润色"。
3. from 必须在原文里逐字出现；如果出现多次，带上足够的上下文让它唯一。
4. 没把握的不列。没有错误就输出 {"fixes": []}。
原文：
%s"""


def group_key(it):
    return (it.get("asset") or re.sub(r"_(ch|qa)\d+$|_(q|rt|rd)\d+$|_g\d+$", "", it["id"]) or it["id"])


def collect():
    texts = {}
    for f in SRC:
        p = os.path.join(C, f)
        if not os.path.exists(p):
            continue
        for it in json.load(open(p, encoding="utf-8")):
            t = it.get("text") or ""
            if not t or it["id"].startswith(SKIP_PREFIX) or not re.search(r"[a-zA-Z]{3}", t):
                continue
            k = group_key(it)
            if k not in texts or len(t) > len(texts[k]):
                texts[k] = t
    return texts


def suggest(texts):
    out = {}
    lock = threading.Lock()
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        futs = {ex.submit(ds, PROMPT % t): k for k, t in texts.items()}
        for fu in concurrent.futures.as_completed(futs):
            k = futs[fu]
            r = fu.result() or {}
            fixes = []
            for f in r.get("fixes") or []:
                fr, to = (f.get("from") or ""), (f.get("to") or "")
                if not fr or not to or fr == to:
                    continue
                n = texts[k].count(fr)
                if n == 0:
                    continue
                fixes.append({"from": fr, "to": to, "why": f.get("why", ""), "count": n})
            with lock:
                out[k] = fixes
    return out


def replace_in(obj, pairs):
    if isinstance(obj, str):
        for fr, to in pairs:
            obj = obj.replace(fr, to)
        return obj
    if isinstance(obj, list):
        return [replace_in(x, pairs) for x in obj]
    if isinstance(obj, dict):
        return {k: replace_in(v, pairs) for k, v in obj.items()}
    return obj


STR_FIELDS = ("text", "question", "options", "ref_answers", "keywords", "evidence", "explain", "note", "sample", "opening", "points", "table", "correct_option", "skill")


def core_pair(fr, to):
    """模型给的 from/to 常带一大段上下文（整句甚至两句），答案/关键词里只有其中一小段，replace 对不上。
    这里用词级 diff 找出真正改动的那几个词，再各带一个词的上下文，作为额外的替换规则。返回 [(from, to), ...]。"""
    import difflib
    a, b = fr.split(), to.split()
    out = []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        lo_a, hi_a = max(0, i1 - 1), min(len(a), i2 + 1)
        lo_b, hi_b = max(0, j1 - 1), min(len(b), j2 + 1)
        ca, cb = " ".join(a[lo_a:hi_a]), " ".join(b[lo_b:hi_b])
        if ca and cb and ca != cb and (ca, cb) not in out:
            out.append((ca, cb))
            # 上下文词带的标点在答案/关键词里往往没有（"a food salad," vs "a food salad"），再加一条去标点的
            sa, sb = " ".join(w.strip(".,!?;:") for w in a[lo_a:hi_a]), " ".join(w.strip(".,!?;:") for w in b[lo_b:hi_b])
            if (sa, sb) != (ca, cb) and (sa, sb) not in out:
                out.append((sa, sb))
    return out or [(fr, to)]


def main():
    args = sys.argv[1:]
    texts = collect()
    print("texts:", len(texts))
    if "--dry" in args:
        s = suggest(texts)
        tot = sum(len(v) for v in s.values())
        json.dump(s, open(FIXES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("suggested fixes:", tot, "->", FIXES)
        for k in sorted(s):
            for f in s[k]:
                print("%-22s | %-40s -> %-40s | x%d | %s" % (k, f["from"][:40], f["to"][:40], f["count"], f["why"]))
        return
    if "--apply" in args:
        s = json.load(open(FIXES, encoding="utf-8"))
        n_items = 0
        for f in SRC:
            p = os.path.join(C, f)
            if not os.path.exists(p):
                continue
            items = json.load(open(p, encoding="utf-8"))
            changed = False
            for it in items:
                k = group_key(it)
                if k in s and s[k]:
                    pairs = [(x["from"], x["to"]) for x in s[k]]
                    for fr, to in list(pairs):
                        for c in core_pair(fr, to):
                            if c not in pairs:
                                pairs.append(c)
                    new = {key: replace_in(it[key], pairs) for key in it if key in STR_FIELDS}
                    if new != {key: it[key] for key in new}:
                        it.update(new)
                        it["asr_fix"] = "%d 处" % len(pairs)
                        n_items += 1
                        changed = True
            if changed:
                json.dump(items, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("applied to", n_items, "items")


if __name__ == "__main__":
    main()
