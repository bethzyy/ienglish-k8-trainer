# -*- coding: utf-8 -*-
"""选择题解析里的“故选 X”字母和标准答案对不上（出题后选项被打乱过，解析还是旧字母）。
逐题让 DeepSeek 判断：解析的推理内容是不是就在说标准答案那个选项 —— 是的话只把字母改对（写进 manual_fixes.json 的 explain），
否则说明答案或解析真有问题 → 打印出来人工看。
用法：python fix_explain_letters.py [--dry]"""
import os, sys, json, re, concurrent.futures
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from verify_items_llm import ds

C = os.path.join(os.path.dirname(HERE), "content")
I = {it["id"]: it for it in json.load(open(os.path.join(C, "items.json"), encoding="utf-8"))}

PROMPT = """一道英语听力选择题，标准答案是 %s。但解析末尾写的字母是 %s（出题后选项被打乱过，解析可能沿用了旧字母）。
题目：%s
A. %s
B. %s
C. %s
解析：%s
原文：%s
请判断：解析里的推理（引用的原文依据、对其它选项的排除）说的到底是不是标准答案 %s 那个选项的内容？
只输出 JSON：{"supports_answer": true/false, "fixed_explain": "把解析里所有过时的选项字母改成现在正确的字母后的完整解析（除字母外一个字都不改；解析里对其它选项的描述若引用了字母也要对应改）", "why": "中文一句话"}
如果解析的推理其实是在论证另一个选项（也就是答案本身可能错了），supports_answer 设为 false。"""


def main():
    dry = "--dry" in sys.argv
    bad = []
    for it in I.values():
        if it["type"] != "choice":
            continue
        ex = it.get("explain") or ""
        letters = set(re.findall(r"(?:故选|应选|答案|正确答案|选)\s*[:：]?\s*([ABC])\b", ex))
        if letters and it["answer"] not in letters:
            bad.append(it)
    print("mismatch:", len(bad))
    MF = os.path.join(C, "manual_fixes.json")
    M = json.load(open(MF, encoding="utf-8"))

    def work(it):
        ex = it["explain"]
        letters = sorted(set(re.findall(r"(?:故选|应选|答案|正确答案|选)\s*[:：]?\s*([ABC])\b", ex)))
        p = PROMPT % (it["answer"], "/".join(letters), it["question"], it["options"][0], it["options"][1], it["options"][2], ex, it["text"][:1500], it["answer"])
        return it, ds(p) or {}

    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        for it, r in ex.map(work, bad):
            ok = r.get("supports_answer")
            fe = (r.get("fixed_explain") or "").strip()
            same = re.sub(r"[ABC]", "", fe) == re.sub(r"[ABC]", "", it["explain"])  # 只允许改字母
            new_letters = set(re.findall(r"(?:故选|应选|答案|正确答案|选)\s*[:：]?\s*([ABC])\b", fe))
            if ok and fe and same and it["answer"] in new_letters and len(new_letters) == 1:
                print("FIX ", it["id"], letters, "->", it["answer"], "|", r.get("why", "")[:60])
                if not dry:
                    M.setdefault(it["id"], {})["explain"] = fe
                    M[it["id"]]["note"] = "解析字母按打乱后的选项改正"
            else:
                print("CHECK", it["id"], "answer", it["answer"], "explain says", letters, "| supports", ok, "|", r.get("why", "")[:80], "| same" if same else "| changed text!")
                if ok and fe and not same:
                    print("      fixed:", fe[:200])
    if not dry:
        json.dump(M, open(MF, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("manual_fixes:", len(M))


if __name__ == "__main__":
    main()
