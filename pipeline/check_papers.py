# -*- coding: utf-8 -*-
"""真题研习（回忆版 papers.json）抽检：每套卷的听后选择/回答/转述要点让 DeepSeek 挑明显的英语错误、拼写、格式不一致。
只标问题不改内容（回忆版是历史记录），明显的拼写/大小写/标点错误可以人工决定改。
用法：python check_papers.py  → content/_papers_check.json + 打印"""
import os, sys, json, concurrent.futures
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from verify_items_llm import ds

C = os.path.join(os.path.dirname(HERE), "content")
P = json.load(open(os.path.join(C, "papers.json"), encoding="utf-8"))

PROMPT = """下面是 %s 北京中考英语听说机考的回忆版答案（考生考后回忆整理，不是官方原文）。请只挑【明显的错误】：英语拼写错误、语法硬伤、明显不完整的词、同一条里格式严重不一致（例如大小写混用不算）。
不要改写、不要润色、不要补充内容。只输出 JSON：
{"issues": [{"part": "choice/qa/retell/read", "index": 序号, "text": "原文条目", "problem": "中文说明≤30字", "fix": "建议改成（只改错处）"}]}
没有问题就输出 {"issues": []}。
内容：
%s"""


def main():
    out = {}
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        futs = {}
        for p in P:
            for pp in p.get("papers", []):
                body = json.dumps(pp.get("parts", {}), ensure_ascii=False)
                futs[ex.submit(ds, PROMPT % (p.get("title", p["id"]) + " " + pp.get("name", ""), body))] = (p["id"], pp.get("name"))
        for fu in concurrent.futures.as_completed(futs):
            k = futs[fu]
            out["%s %s" % k] = (fu.result() or {}).get("issues", [])
    json.dump(out, open(os.path.join(C, "_papers_check.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n = 0
    for k in sorted(out):
        for i in out[k]:
            n += 1
            print(k, "|", i.get("part"), i.get("index"), "|", i.get("text"), "|", i.get("problem"), "|", i.get("fix"))
    print("issues:", n)


if __name__ == "__main__":
    main()
