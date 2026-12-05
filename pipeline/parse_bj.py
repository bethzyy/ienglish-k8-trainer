# -*- coding: utf-8 -*-
"""解析北京中考听力真题 txt（2009–2016，来源 hxen.net）→ content/papers_bj.json
结构：[{year, src, groups:[{kind, qnums:[..], questions:[{num, q, options[3], answer, answer_src}]}], missing:[...]}]
答案来源：文件里的答案行；缺答案的年份由 answer=None 标出，后续用录音转写 + GLM 补全并人工核对。
"""
import os, re, json, glob

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
SRC = os.path.join(ROOT, "research", "audio", "北京中考英语听力_hxen")
OUT = os.path.join(ROOT, "content", "papers_bj.json")

Q_RE = re.compile(r"^\s*(\d{1,2})\s*[.．、]\s*(.*)$")
GRP_RE = re.compile(r"(听一段|请听一段|听下面一段|听第)[^。]*?(对话|独白)[^。]*?(?:完成|回答)[^。]*?第?\s*(\d{1,2})\s*(?:至|到|[-–~—]|和|与|、)?\s*(\d{1,2})?\s*(?:小题|题)")
OPT_SPLIT = re.compile(r"\s*[Ａ-ＣA-C]\s*[.．]\s*")
LETTER = re.compile(r"^\s*([Ａ-ＣA-C])\s*[.．]\s*(.*)$")


def clean(s):
    s = s.replace("\xa0", " ").replace("Ａ", "A").replace("Ｂ", "B").replace("Ｃ", "C").replace("．", ".").replace("，", ", ")
    s = re.sub(r"小\s+题", "小题", s)  # 2012 网页里 “第11至第13小 题” 中间有空格
    s = re.sub(r"<\?xml[^>]*>", "", s)
    s = re.sub(r"\s+/ ", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_answers(text, year):
    """返回 {题号: 字母}"""
    ans = {}
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for l in lines:
        for m in re.finditer(r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s+((?:[A-C]{2,6}\s*)+)(?=\s+\d{1,2}\s*[-–]|\s*$)", l):
            a, b = int(m.group(1)), int(m.group(2))
            letters = "".join(re.findall(r"[A-C]", m.group(3)))
            for i, ch in enumerate(letters[: b - a + 1]):
                ans[a + i] = ch
        m = re.match(r"^((?:\d{1,2}\s*[.．、]\s*[A-C]\s*){5,})$", l)
        if m:
            for n, ch in re.findall(r"(\d{1,2})\s*[.．、]\s*([A-C])", l):
                ans[int(n)] = ch
            continue
        if re.match(r"^[A-C]{3,}(\s+[A-C]{3,})+$", l) and len("".join(l.split())) >= 14:
            letters = "".join(l.split())
            for i, ch in enumerate(letters):
                ans[i + 1] = ch
    return ans


JUNK = re.compile(r"(\s\d+\s*/\s*\d+\s|本栏目更多同类内容|下一页|上一页|首页|尾页|----- 第|正文\s*$)")
# OCR 丢字母 / 粘连的手工修补：年份 → 题号 → 三个选项（None 表示用解析结果）
PATCH = {
    "2012": {6: ["Turn right.", "Turn left.", "Go forward."],
             8: ["The study.", "The living room.", "The bedroom."], 9: ["After breakfast.", "After lunch.", "After dinner."],
             10: ["A reporter.", "An actor.", "A doctor."], 11: ["He is thirsty.", "His feet hurt.", "He feels cold."],
             13: ["The man enjoys running.", "The man wants to win the race.", "The woman will run with the man."]},
    "2013": {7: ["A little nervous.", "A little sad.", "A little worried."], 10: ["On Park Road.", "At King Square.", "In Long Street."],
             14: ["Two.", "Three.", "Six."]},
    "2014": {9: ["On the first floor.", "On the second floor.", "On the sixth floor."], 16: ["Making good plans.", "Making your own decision.", "Making good use of your knowledge."]},
    "2009": {16: ["Skills and experience.", "Interests and skills.", "Experience and choices."],
             18: ["By mail.", "Over the phone.", "On the Internet."]},
    "2015": {9: ["Playing the guitar.", "Playing the piano.", "Playing the violin."], 10: ["To France.", "To Australia.", "To China."]},
}
QFIX = {
    "2010": {6: "Which page will Kate read?"},
    "2012": {13: "What can you learn from the conversation?", 15: "What do the students usually do during the lesson?", 16: "What does the speaker think of his way of teaching?"},
    "2014": {14: "What's the girl doing now?", 15: "How long has the girl studied in the school?", 16: "What's the girl's advice on creating the future?"},
}


def parse_paper(path):
    text = open(path, encoding="utf-8").read()
    year = os.path.basename(path)[:4]
    lines = text.splitlines()
    # 只取“二、听对话或独白”到“三、”之间
    s = next((i for i, l in enumerate(lines) if re.search(r"二、\s*听(下面)?(对话|独白)", l)), 0)
    e = next((i for i, l in enumerate(lines) if i > s and re.search(r"^\s*三、", l)), len(lines))
    body = lines[s:e]
    answers = parse_answers(text, year)
    patch = PATCH.get(year, {})
    groups, cur, cur_q, cur_opts, cur_letter = [], None, None, None, None

    def flush_q():
        nonlocal cur_q, cur_opts, cur_letter
        if cur_q is not None and cur is not None:
            opts = patch.get(cur_q) or cur_opts or []
            if len(opts) == 3:
                cur["questions"].append({"num": cur_q, "q": cur["q"].strip(), "options": [clean(o) for o in opts], "answer": answers.get(cur_q)})
            else:
                cur["bad"].append({"num": cur_q, "q": cur["q"].strip(), "options": opts})
        cur_q = cur_opts = cur_letter = None

    def flush_g():
        nonlocal cur
        flush_q()
        if cur and cur["questions"]:
            groups.append(cur)
        cur = None

    for raw in body:
        l = clean(re.sub(r"<\?xml[^>]*>", "", raw))
        if not l:
            continue
        if re.search(r"^\s*三、", raw.strip()) or re.search(r"中考英语听力MP3下载|试题答案|参考答案|^来源", l):
            break
        g = GRP_RE.search(l)
        if g and not Q_RE.match(l):
            flush_g()
            nums = [int(x) for x in re.findall(r"\d{1,2}", l) if int(x) <= 20]
            qnums = list(range(nums[0], nums[-1] + 1)) if nums else []
            cur = {"kind": "monologue" if g.group(2) == "独白" else "dialogue", "header": l, "qnums": qnums, "questions": [], "bad": []}
            continue
        m = Q_RE.match(l)
        if m and cur is not None:
            flush_q()
            cur_q = int(m.group(1)); rest = m.group(2); cur_opts = []; cur_letter = None
            cur = cur or {"kind": "dialogue", "header": "", "qnums": [], "questions": [], "bad": []}
            rest = JUNK.split(rest)[0]
            parts = re.split(r"(?:\s+|(?<=[.?]))\s*(?<![A-Za-z])(?=[A-C]\s*[.．]\s*\S)", rest)
            if len(parts) > 1:
                cur["q"] = parts[0].strip()
                cur_opts = [re.sub(r"^[A-C]\s*[.．]\s*", "", p).strip() for p in parts[1:] if p.strip()]
            else:
                cur["q"] = rest.strip()
            continue
        if cur is not None:
            if cur_q is None:
                continue
            l = JUNK.split(l)[0]
            if not l:
                continue
            if LETTER.match(l) or re.match(r"^[.、,]\s*[A-C]\s*[.．]", l):
                # 一行可能三个："A. x    B. y    C. z"；OCR 可能丢空格："room.C. z"
                segs = re.split(r"(?:\s+|^|(?<=[.?]))\s*(?<![A-Za-z])(?=[A-C]\s*[.．]\s*\S)", re.sub(r"^[.、,]\s*", "", l))
                for sg in segs:
                    mm = LETTER.match(sg.strip())
                    if mm:
                        cur_letter = mm.group(1); cur_opts.append(mm.group(2).strip())
                    elif cur_letter and cur_opts:
                        cur_opts[-1] += " " + sg.strip()
            else:
                if cur_opts and not re.match(r"^\s*\d+\s*$|^/$", l):
                    cur_opts[-1] += " " + l   # 换行的选项续行
                elif not cur_opts:
                    cur["q"] += " " + l
    flush_g()
    # OCR 文字修补（题干）
    qfix = QFIX.get(year, {})
    for g in groups:
        for q in g["questions"]:
            if q["num"] in patch:
                q["options"] = patch[q["num"]]
            if q["num"] in qfix:
                q["q"] = qfix[q["num"]]
            q["options"] = [o.strip().rstrip("/") + ("" if o.strip().endswith((".", "?", "!")) else ".") for o in q["options"]]
    # 2010 原文把所有段落都写成“独白”，实为对话；按题干修正
    if year == "2010":
        kinds = ["dialogue", "dialogue", "dialogue", "dialogue", "monologue", "monologue"]
        for g, k in zip(groups, kinds):
            g["kind"] = k
    if year == "2012":
        for g in groups:
            if g["qnums"] and g["qnums"][0] == 14:
                g["kind"] = "monologue"
    return {"year": year, "src": os.path.basename(path), "groups": groups, "answers": answers}


def main():
    papers = []
    for p in sorted(glob.glob(os.path.join(SRC, "*.txt"))):
        pp = parse_paper(p)
        papers.append(pp)
        miss = [q["num"] for g in pp["groups"] for q in g["questions"] if not q["answer"]]
        bad = [(b["num"], b["options"]) for g in pp["groups"] for b in g["bad"]]
        print("%s: %d groups, %d questions, no-answer: %s, bad: %s" % (pp["year"], len(pp["groups"]), sum(len(g["questions"]) for g in pp["groups"]), miss, bad))
        for g in pp["groups"]:
            for q in g["questions"]:
                if len(q["options"]) != 3 or any(not o for o in q["options"]):
                    print("   !! options problem", q)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(papers, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", OUT)


if __name__ == "__main__":
    main()
