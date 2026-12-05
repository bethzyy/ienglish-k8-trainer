# -*- coding: utf-8 -*-
"""把 research 下的“真题回忆版”Markdown 整理成 content/papers.json（供“真题回忆”页面浏览）。
回忆版只有答案没有题干和录音，不能做成听力题；价值在于：考生回忆的答案风格（听后回答怎么说才得分）、
常见失分点、转述/朗读话题。"""
import os, re, json, sys

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
SRC = [os.path.join(ROOT, "research", "04_真题回忆版_2018-2024.md")]
OUT = os.path.join(ROOT, "content", "papers.json")
PARTS = {"听后选择": "choice", "听后回答": "qa", "听后记录": "record", "听后转述": "retell", "朗读短文": "read"}


def split_answers(line):
    line = line.strip()
    if re.match(r"^\d+\.\s", line):
        parts = re.split(r"\s{2,}(?=\d+\.\s)|\s+(?=\d+\.\s)", line)
        out = []
        for p in parts:
            m = re.match(r"^(\d+)\.\s*(.+)$", p.strip())
            if m:
                out.append(m.group(2).strip().replace("**", ""))
        return out
    return [line.replace("**", "")] if line else []


def parse(path):
    txt = open(path, encoding="utf-8").read()
    exams = []
    exam = None
    paper = None
    part = None
    for raw in txt.splitlines():
        line = raw.rstrip()
        m = re.match(r"^# [一二三四五六七八九十]+、(\d{4}) 年(第[一二]次)（([^）]+)）\s*·\s*(.*)$", line)
        if m:
            rest = m.group(4)
            exam = {"id": "exam_%s_%s" % (m.group(1), "1" if m.group(2) == "第一次" else "2"), "year": int(m.group(1)), "session": m.group(2),
                    "date": m.group(3).split("，")[0].strip(), "format": "新题型" if "新题型" in rest else "旧题型",
                    "title": "%s 年%s（%s）" % (m.group(1), m.group(2), m.group(3).split("，")[0].strip()), "notes": [], "papers": []}
            exams.append(exam); paper = None; part = None
            continue
        if exam is None:
            continue
        m = re.match(r"^## ([A-C]) 卷（([^）]*)）", line)
        if m:
            paper = {"name": "%s 卷" % m.group(1), "sessions": m.group(2).strip(), "parts": {}, "source": ""}
            exam["papers"].append(paper); part = None
            continue
        m = re.match(r"^\*\*(听后选择|听后回答|听后记录|听后转述|朗读短文)([^*]*)\*\*[：:]?\s*(.*)$", line)
        if m:
            if paper is None:  # 早期回忆没有分卷
                paper = {"name": "回忆版", "sessions": "", "parts": {}, "source": ""}
                exam["papers"].append(paper)
            names = re.findall("听后选择|听后回答|听后记录|听后转述|朗读短文", m.group(1) + m.group(2))
            part = [PARTS[n] for n in names]
            tail = m.group(3).strip().replace("**", "")
            if tail:
                for p in part:
                    paper["parts"][p] = tail if p in ("retell", "read") else split_answers(tail)
            continue
        if line.startswith("**争议与失分点") or re.match(r"^\*\*(话题与难度|难度|难度与话题)[^*]*\*\*", line):
            if paper is not None and paper["parts"].get("_cur"):
                del paper["parts"]["_cur"]
            part = "notes"
            m2 = re.match(r"^\*\*[^*]*\*\*[—\-：:]?\s*(.*)$", line)
            if m2 and m2.group(1).strip():
                exam["notes"].append(m2.group(1).strip().replace("**", ""))
            continue
        if line.startswith("来源：") or line.startswith("来源:"):
            src = line[3:].strip()
            if exam["notes"] and part == "notes":
                exam["notes"][-1] += "  来源：" + src
            elif paper is not None:
                paper["source"] = src
            continue
        if line.startswith("> ") and paper is not None and part and part != "notes":
            for p in part:
                paper["parts"][p] = (paper["parts"].get(p, "") + " " + line[2:].strip()).strip()
            continue
        if line.strip() == "暂无回忆" and paper is not None and not part:
            paper["parts"]["_note"] = "暂无回忆"
            continue
        if not line.strip() or line.startswith("---") or line.startswith(">") or line.startswith("# "):
            if line.startswith("# ") or line.startswith("---"):
                exam = None; paper = None
            continue
        if part == "notes":
            if line.startswith("- "):
                exam["notes"].append(line[2:].strip().replace("**", ""))
            continue
        if paper is not None and part:
            if line.strip() == "暂无回忆":
                for p in part:
                    paper["parts"].setdefault(p, "暂无回忆")
                continue
            if line.startswith("> "):
                for p in part:
                    paper["parts"][p] = (paper["parts"].get(p, "") + " " + line[2:].strip()).strip()
                continue
            if re.match(r"^\s*\d+\.\s", line):
                for p in part:
                    if p in ("retell", "read"):
                        paper["parts"][p] = (paper["parts"].get(p, "") + " " + line.strip()).strip()
                    else:
                        paper["parts"].setdefault(p, []).extend(split_answers(line))
                continue
            # 普通文字行：并到当前部分
            for p in part:
                cur = paper["parts"].get(p, "")
                if isinstance(cur, list):
                    paper["parts"][p] = cur
                else:
                    paper["parts"][p] = (cur + " " + line.strip()).strip()
    return exams


def clean(v):
    if isinstance(v, str):
        return re.sub(r"\s+", " ", v.replace("**", "")).strip()
    if isinstance(v, list):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    return v


def main():
    out = []
    for p in SRC:
        if os.path.exists(p):
            out.extend(parse(p))
    out = clean(out)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for e in out:
        print(e["title"], e["format"], len(e["papers"]), "卷", "| notes:", len(e["notes"]))
        for pp in e["papers"]:
            print("   ", pp["name"], {k: (len(v) if isinstance(v, list) else v[:30]) for k, v in pp["parts"].items()})
    print("exams:", len(out))


if __name__ == "__main__":
    main()
