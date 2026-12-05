# -*- coding: utf-8 -*-
"""其他省市中考英语听力真题录音 → 单段材料（真人原声），供 GLM 出听后选择/听后回答题。
复用 segment_bj 的清洗与配对逻辑（话轮 → 朗读段 → 第一遍/第二遍配对）。
用法：python segment_zt.py [--dry] [--min 12] [--max 120]
输入：content/transcripts/OTHER/*.json（transcribe_assets.py --only OTHER 生成）
输出：content/audio/zt_<城市拼音>_<年份>_<序号>.mp3 + content/assets_zt.json
"""
import os, re, sys, json, glob, subprocess, difflib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import segment_bj as B

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
SRC = os.path.join(ROOT, "research", "audio", "其他省市中考英语听力_hxen")
TR = os.path.join(ROOT, "content", "transcripts", "OTHER")
AUD = os.path.join(ROOT, "content", "audio")
OUT = os.path.join(ROOT, "content", "assets_zt.json")
FF = os.path.join(ROOT, "ffmpeg.exe")
if not os.path.exists(FF):
    FF = "ffmpeg"

PINYIN = {"上海": "shanghai", "武汉": "wuhan", "杭州": "hangzhou", "重庆": "chongqing", "江西": "jiangxi", "陕西": "shaanxi",
          "安徽": "anhui", "长沙": "changsha", "成都": "chengdu", "北京": "beijing", "天津": "tianjin", "南京": "nanjing", "广州": "guangzhou"}

NUMS = r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)"
PROVINCES = {"江西", "安徽", "陕西", "浙江", "江苏", "四川", "湖南", "河北", "河南", "山东", "山西", "广东", "湖北", "福建", "云南", "贵州", "广西",
             "辽宁", "吉林", "黑龙江", "海南", "甘肃", "青海", "宁夏", "新疆", "西藏", "内蒙古", "台湾"}  # 省级单位：文件名里不一定带"省"，标注要写"省"
PROMPT_HEAD = re.compile(r"^(?:(?:text|number|next|question|part|section|dialogue|passage)\s+)?" + NUMS + r"\s*[.,:)]?\s+(?=[A-Z\"'])", re.I)
INTRO_HEAD = re.compile(r"^(hello|good (morning|afternoon)|boys and girls|dear (friends|students))\b[^?]{0,40}(everyone|boys and girls|listening test)", re.I)
NUMW_ONLY = re.compile(r"\b(\d+(st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(year|grade|time|lesson|day)\b", re.I)


def cut(src, dst, start, end):
    ss = max(0, start - 0.3)
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", src, "-ss", "%.2f" % ss, "-to", "%.2f" % (end + 0.4),
                    "-ac", "1", "-ar", "22050", "-b:a", "48k", dst], check=True)


def speakers_of(text):
    """粗略判断说话人数：有问句且 ≥15 词算对话，否则算独白。"""
    return 2 if text.count("?") >= 1 and len(B.toks(text)) >= 15 else 1


def clean_text(text, common):
    """去掉题号提示（Text 8. / Number nine / 7.），判断是否为开场白/幻觉"""
    t = text.strip()
    while True:
        t2 = PROMPT_HEAD.sub("", t).strip()
        if t2 == t:
            break
        t = t2
    low = t.lower()
    # 开头被读出来的题干（"Question. What are they going to do?"）不是材料，剥掉；剩下太短的会在后面被丢
    t = re.sub(r"^questions?\s*[,.:]?\s+(what|where|when|why|who|whose|whom|how|which|does|do|did|is|are|can|could|will|would|shall)\b[^?]*\?", "", t, flags=re.I).strip()
    low = t.lower()
    narrator = low.startswith(("hello friends", "hello everyone", "hi everyone", "hello boys and girls", "hello, boys and girls")) or low.count("i am from") >= 2  # 录音里的旁白自我介绍 / 转写幻觉
    if narrator or INTRO_HEAD.search(low) or "hello everyone" in low or "listening test" in low or "next video" in low or ("i am from" in low and len(B.toks(t)) < 30):
        return "", "intro"
    ws = B.toks(t)
    if not ws:
        return "", "empty"
    if len(ws) <= 40 and sum(1 for w in ws if w in common) < 0.4 * len(ws):
        return "", "junk"  # "3rd year 2nd year 3rd year…" 这类幻觉
    if len(NUMW_ONLY.findall(t)) >= 2:
        return "", "junk"
    return t, "ok"


def similar(a, b):
    return difflib.SequenceMatcher(None, B.toks(a), B.toks(b)).ratio()


def is_dup(a, b):
    """同一份材料被切断了再配对：开头 10 个词相同也算重复"""
    ta, tb = B.toks(a), B.toks(b)
    if len(ta) >= 10 and len(tb) >= 10 and ta[:10] == tb[:10]:
        return True
    return similar(a, b) > 0.75


QHEAD = re.compile(r"\bquestions?\b[,.:;]?\s*(what|where|when|why|who|whose|whom|how|which|does|do|did|is|are|can|could|will|would|shall)\b", re.I)


def advance_start(tr, best, text):
    """题干（Question. …?）在音频开头，文本已剥掉 → 音频起点挪到材料第一个词"""
    toks = B.toks(text)
    if not toks:
        return best
    first = re.sub(r"[^a-z0-9]", "", toks[0].lower())
    seen_q = False
    for s in tr["segments"]:
        for w in s.get("words", []):
            if not (best["start"] - 0.05 <= w["s"] <= best["end"]):
                continue
            wv = re.sub(r"[^a-z0-9]", "", w["w"].lower())
            if wv == "question":
                seen_q = True
                continue
            if seen_q and first and wv == first:
                nb = dict(best)
                nb["start"] = w["s"]
                return nb
    return best


def trim_question(tr, best, text):
    """有的城市（上海/重庆）在对话后面把题目也读出来了 → 音频在 "Question…" 之前截断，文本同步截断"""
    if not QHEAD.search(text):
        return best, text
    qpos = None
    for s in tr["segments"]:
        for w in s.get("words", []):
            if best["start"] - 0.05 <= w["s"] <= best["end"] and re.sub(r"[^a-z]", "", w["w"].lower()) == "question":
                qpos = w["s"]
                break
        if qpos:
            break
    if not qpos or qpos - best["start"] < 3:
        return best, text
    m = QHEAD.search(text)
    nb = dict(best)
    nb["end"] = qpos - 0.2
    nb["ntok"] = len(B.toks(text[:m.start()]))
    return nb, text[:m.start()].strip()


def main():
    global OUT
    args = sys.argv[1:]
    dry = "--dry" in args
    nmin = int(args[args.index("--min") + 1]) if "--min" in args else 12
    nmax = int(args[args.index("--max") + 1]) if "--max" in args else 120
    only = [x for x in args[args.index("--only") + 1].split(",") if x] if "--only" in args else None  # 只处理文件名含这些片段的
    if "--out" in args:  # 并行流水线：每个分片写自己的文件，最后再合并
        OUT = args[args.index("--out") + 1]
    assets = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else []
    have = set(a["id"] for a in assets)
    for jp in sorted(glob.glob(os.path.join(TR, "*.json"))):
        base = os.path.splitext(os.path.basename(jp))[0]
        if only and not any(x in base for x in only):
            continue
        m = re.match(r"(\d{4})_(.+?)中考英语听力(.*)$", base)
        if not m:
            print("skip", base)
            continue
        year, city_raw = m.group(1), m.group(2)
        city = city_raw.rstrip("省市")
        unit = "省" if (city_raw.endswith("省") or city in PROVINCES) else "市"
        py = PINYIN.get(city, "x")
        mp3 = os.path.join(SRC, base + ".mp3")
        if not os.path.exists(mp3):
            print("no mp3 for", base)
            continue
        tr = json.load(open(jp, encoding="utf-8"))
        rs = B.readings(tr)
        common = B.COMMON  # readings() 里算好的常用词表
        pairs = B.pair_up(rs)
        stats = {"intro": 0, "junk": 0, "dup": 0, "short": 0}
        # 第一遍：收集候选（text, best, paired, sim）
        cands = []
        for pr in pairs:
            first = B.whole(rs, pr[0])
            second = B.whole(rs, pr[1]) if pr[1] is not None else None
            best = first if (second is None or first["ntok"] >= second["ntok"]) else second
            if not (nmin <= best["ntok"] <= nmax):
                stats["short"] += 1
                continue
            text, why = clean_text(best["text"], common)
            if not text:
                stats[why] = stats.get(why, 0) + 1
                continue
            if re.match(r"(?i)^\s*(?:questions?\s*[,.:]?\s+)?(?:\d+\s*)?questions?\s*[,.:]?\s+\w+", best["text"]) and not text.lower().startswith("question"):
                best = advance_start(tr, best, text)  # 开头的题干被剥掉了，音频起点也要跳过它
            best, text = trim_question(tr, best, text)
            if len(B.toks(text)) < nmin:
                stats["short"] += 1
                continue
            cands.append({"text": text, "best": best, "paired": second is not None, "sim": round(pr[2], 2)})
        # 第二遍：去重（同一份材料被切断/没配上对 → 保留最完整的那一段）
        kept = []
        for c in cands:
            di = next((i for i, t in enumerate(kept) if is_dup(c["text"], t["text"])), None)
            if di is None:
                kept.append(c)
            elif len(B.toks(c["text"])) > len(B.toks(kept[di]["text"])):
                kept[di] = c
                stats["dup"] += 1
            else:
                stats["dup"] += 1
        # 第三遍：编号、切音频
        made = []
        for k, c in enumerate(kept, 1):
            text, best = c["text"], c["best"]
            aid = "zt_%s_%s_%02d" % (py, year, k)
            dst = os.path.join(AUD, aid + ".mp3")
            a = {"id": aid, "kind": "monologue" if speakers_of(text) == 1 else "dialogue",
                 "source": "%s年%s%s中考英语听力真题" % (year, city, unit), "license": "内部练习用，不分发（版权归当地教育考试院）",
                 "file": "audio/" + aid + ".mp3", "text": text, "words": len(B.toks(text)),
                 "speakers": ["W", "M"] if speakers_of(text) == 2 else ["M"],
                 "caption_coverage": 1.0, "paired": c["paired"], "sim": c["sim"],
                 "duration": round(best["end"] - best["start"], 1), "status": "new"}
            if aid in have:
                continue
            if not dry:
                cut(mp3, dst, best["start"], best["end"])
            assets.append(a)
            made.append(a)
        print("%s: %d readings -> %d pairs -> %d assets  (skip %s)" % (base, len(rs), len(pairs), len(kept), stats))
        for a in made:
            print("   %s %.1fs %dw %s%s | %s" % (a["id"], a["duration"], a["words"], a["kind"][:4], "" if a["paired"] else " (single)", a["text"][:80]))
    if not dry:
        json.dump(assets, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("total assets:", len(assets))


if __name__ == "__main__":
    main()
