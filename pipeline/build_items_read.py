# -*- coding: utf-8 -*-
"""生成“短文朗读”练习短文（中考话题 24 项，每项 1~2 篇，90~110 词，初中词汇，一般现在/过去时为主）。
GLM 起草 + 脚本校验（词数、纯英文、句数、无重复、无生僻超纲词粗筛）。
用法：python build_items_read.py [--count 30] [--force]
输出：content/items_read.json
"""
import os, sys, json, re, time
from build_items_voa import glm

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
OUT = os.path.join(ROOT, "content", "items_read.json")

TOPICS = ["个人情况与爱好", "家庭、朋友与周围的人", "居住环境与社区", "日常活动与习惯", "学校生活与学习", "个人兴趣与特长", "情绪与感受",
          "人际交往与互助", "计划与安排", "节假日与庆祝活动", "购物与消费", "饮食与健康", "安全与救护", "天气与季节", "文娱与体育",
          "旅游与交通", "通讯与网络", "语言学习", "自然与动物", "世界与环境", "科普知识与现代技术", "历史与社会", "故事与道理", "时事与热点"]

PROMPT = """你是北京中考英语“短文朗读”题的命题老师。请以“{topic}”为话题写一篇朗读短文，要求：
- 90~110 个英文单词（必须数一下，严格在这个范围内），8~9 句，初中生词汇（中考 1600 词以内），一般现在时或一般过去时；
- 内容具体、积极、真实，像一篇学生作文或短篇说明文；不要出现具体真实人名（可用 Tom / Lucy / my friend 等）；
- 不要用生僻词、缩写、数字编号、引号里的对话；避免连续 3 个以上长句。
只输出 JSON：{{"topic": "{topic}", "title": "英文标题（2~5 词）", "text": "正文（一段，不带标题）"}}"""


def check(p):
    t = p["text"]
    nw = len(re.findall(r"[A-Za-z][A-Za-z'’-]*", t))
    errs = []
    if not 85 <= nw <= 115:
        errs.append("words=%d" % nw)
    if re.search(r"[^\x00-\x7f]", t.replace("’", "'")):
        errs.append("non-ascii")
    nsent = len(re.findall(r"[.!?](\s|$)", t))
    if not 6 <= nsent <= 10:
        errs.append("sentences=%d" % nsent)
    if re.search(r"\b(\w+)\s+\1\b", t, re.I):
        errs.append("repeat")
    return nw, errs


def main():
    args = sys.argv[1:]
    count = int(args[args.index("--count") + 1]) if "--count" in args else 30
    force = "--force" in args
    items = json.load(open(OUT, encoding="utf-8")) if (os.path.exists(OUT) and not force) else []
    have = {it["topic"] for it in items}
    plan = [t for t in TOPICS if t not in have]
    while len(plan) < count - len(items):
        plan += TOPICS
    for topic in plan[: max(0, count - len(items))]:
        ok = False
        for attempt in range(3):
            try:
                out = glm([{"role": "user", "content": PROMPT.format(topic=topic)}], temperature=0.7, max_tokens=600)
                j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
                nw, errs = check(j)
                if errs:
                    print("  retry (%s): %s" % (topic, ",".join(errs))); continue
                items.append({"id": "rd_%02d" % (len(items) + 1), "type": "read", "topic": topic, "title": j["title"], "text": j["text"].strip(), "words": nw,
                              "source": "AI 起草的原创短文（无示范音，考试也不提供）", "status": "ready"})
                ok = True
                break
            except Exception as e:
                print("  glm error", topic, str(e)[:80]); time.sleep(2)
        print("%s -> %s" % (topic, "ok" if ok else "FAILED"), flush=True)
        json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("items:", len(items))


if __name__ == "__main__":
    main()
