# -*- coding: utf-8 -*-
"""按题组切分北京中考听力真题录音（整段 mp3 → 每段对话/独白的一遍音频）。
依据：whisper 话轮模式转写（content/transcripts/BJ/*.json，mode=utterances）+ 题目结构（content/papers_bj.json）。
思路：
  1. 同一话轮（utt）里的 whisper 句子合并成一个“朗读段”；去掉幻觉句（no_speech 高且很短 / E E E / 拼音样的中文提示）、
     结尾的单个字母、原地打转的重复；去掉开头孤立的数字词（中文提示被听成 Five.）；第一个 “Number one / One.” 之前的考试说明不要；
  2. 每个朗读段找后面 60 秒内最像的一段 → 第一遍/第二遍；被静音切成两半的材料（相邻两对）合并；
  3. 很短的单遍（中文导语的幻觉）不要；最前面的 n 对短朗读 = 图片题（没有图片，不用），n = 第一个题组题号 - 1；
  4. 剩下的按顺序对应试卷里的题组；每题组取词数多的那一遍作为音频和原文；多出来的尾部段落 = “听对话记录关键信息”等，做转述/朗读材料。
输出：content/audio/bj<year>_g<q0>.mp3 + content/assets_bj.json
用法：python segment_bj.py [--year 2013] [--dry]
"""
import os, sys, json, re, subprocess, difflib

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
AUD = os.path.join(ROOT, "research", "audio", "北京中考英语听力_hxen")
TR = os.path.join(ROOT, "content", "transcripts", "BJ")
OUT_A = os.path.join(ROOT, "content", "audio")
OUT_J = os.path.join(ROOT, "content", "assets_bj.json")
NUMW = r"(number\s+)?(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\d{1,2})"
STOP = set("a i am is are the to of and in it on at my me we he she you do be ok oh no so up if or an as by go us s".split())
COMMON = set()


def toks(s):
    return re.findall(r"[a-z0-9']+", s.lower())


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def is_frag(short, long_):
    """短段的前 6 个词在长段里连续出现 = 它是长段的碎片/重复开头"""
    a, b = toks(short), toks(long_)
    if len(a) < 6:
        return False
    return " ".join(a[:6]) in " ".join(b)


def is_junk(text, common):
    """幻觉：E. E. E. / Z Z Z 这种单字母串，或拼音样的中文提示（Pin 3 hua, hua 2 bai）"""
    ws = toks(text)
    if not ws:
        return True
    if sum(1 for w in ws if len(w) <= 1) >= max(3, 0.5 * len(ws)):
        return True
    if len(ws) <= 25 and sum(1 for w in ws if w in common) < 0.5 * len(ws):
        return True
    # 循环重复：同一个 4 词短语出现 ≥3 次，且占了全文 1/3 以上（"I am from Guangxi and I am from Guangxi…"）
    grams = [" ".join(ws[i:i + 4]) for i in range(max(0, len(ws) - 3))]
    if grams:
        top = max(grams.count(g) for g in set(grams))
        if top >= 3 and top * 4 >= len(ws) / 3:
            return True
    return False


def collapse_loops(words):
    """whisper 在一段话轮里原地打转（同一句连续出现多次、时间戳重叠）→ 文本只留一份（不影响音频切点）。
    短模式（1~2 个词）要重复 ≥3 次才算打转，长的（≥3 个词）重复 2 次就算"""
    out, i = [], 0
    while i < len(words):
        hit = 0
        for p in range(1, 13):
            if i + 2 * p > len(words):
                break
            a = [norm(w["w"]) for w in words[i:i + p]]
            reps = 1
            while i + (reps + 1) * p <= len(words) and [norm(w["w"]) for w in words[i + reps * p:i + (reps + 1) * p]] == a:
                reps += 1
            if (p >= 3 and reps >= 2) or (p < 3 and reps >= 3):
                hit = p
                break
        if hit:
            a = [norm(w["w"]) for w in words[i:i + hit]]
            out.extend(words[i:i + hit]); i += hit
            while i + hit <= len(words) and [norm(w["w"]) for w in words[i:i + hit]] == a:
                i += hit
        else:
            out.append(words[i]); i += 1
    return out


def readings(tr):
    """话轮 → 朗读段列表：{s,e,start,end,text,ntok,num}"""
    segs = [s for s in tr["segments"] if s.get("utt")]
    # 常用英文词：整份录音里出现 ≥2 次的词（每段材料读两遍，真词都会重复；拼音幻觉只出现一次）
    cnt = {}
    for s in segs:
        for w in set(toks(s["text"])):
            cnt[w] = cnt.get(w, 0) + 1
    common = {w for w, c in cnt.items() if c >= 2 and len(w) >= 2} | STOP
    global COMMON
    COMMON = common
    utts, cur, key = [], [], None
    for s in segs:
        if s["utt"] != key:
            if cur:
                utts.append(cur)
            cur, key = [], s["utt"]
        cur.append(s)
    if cur:
        utts.append(cur)
    out = []
    for segs_ in utts:
        s0, e0 = segs_[0]["utt"][0], segs_[0]["utt"][1]
        words = []
        for sg in segs_:
            if (sg.get("nsp", 0) > 0.5 and len(toks(sg["text"])) <= 3) or is_junk(sg["text"], common):
                continue
            words.extend({"w": w["w"].strip(), "s": w["s"], "e": w["e"]} for w in sg.get("words", []))
        words = [w for w in words if re.search(r"[A-Za-z0-9]", w["w"])]
        words.sort(key=lambda w: w["s"])
        # 开头孤立的数字词（中文提示被听成 Five.）：与后一个词间隔 >0.5s 且后面还有词
        num = 0
        while len(words) >= 2 and re.fullmatch(NUMW, words[0]["w"].lower().rstrip(".")) and words[1]["s"] - words[0]["e"] > 0.5:
            words = words[1:]; num += 1
        # 结尾的单个字母（K. K. / Z Z Z）不是真人说的
        while words and len(norm(words[-1]["w"])) <= 1 and norm(words[-1]["w"]) not in ("a", "i"):
            words = words[:-1]
        if not words:
            continue
        kept = collapse_loops(words)
        text = " ".join(w["w"] for w in kept)
        text = re.sub(r"\s+([,.?!;:])", r"\1", text)
        text = re.sub(r"\s*-\s*", "-", text)
        out.append({"s": s0, "e": e0, "start": words[0]["s"], "end": words[-1]["e"], "text": text, "ntok": len(toks(text)), "num": num,
                    "nsp": max(sg.get("nsp", 0) for sg in segs_)})
    # 开头的考试说明/中文导语：第一个 “Number one / One.” 之前的东西不要
    first = next((i for i, r in enumerate(out) if r["num"] or re.match(r"^number\s*(\d{1,2}|one|two|three|four|five)\b", r["text"].lower())), None)
    if first:
        out = out[first:]
    return out


def pair_up(rs):
    """每个朗读段找后面 60 秒内最像的一段（相似度 >0.6）→ 第一遍/第二遍；相邻的两对（同一材料被静音切成两半）合并。
    返回 [[first_parts, second_parts or None, sim], ...]，parts 是朗读段下标列表"""
    used = [False] * len(rs)
    pairs = []
    for i, a in enumerate(rs):
        if used[i]:
            continue
        used[i] = True
        best, bj = 0.0, None
        ta = toks(a["text"])
        if a["ntok"] >= 4:
            for j in range(i + 1, len(rs)):
                b = rs[j]
                if b["s"] - a["e"] > (90 if a["ntok"] < 20 else 60):
                    break  # 短小段（对话中间的一句问话）的"第二遍"可能隔 70 多秒（2010 Tim 对话）；长段只看 60 s 内，更远的交给整段归并（2016 独白第二段）
                if used[j]:
                    continue
                r = difflib.SequenceMatcher(None, ta, toks(b["text"])).ratio()
                if r > best:
                    best, bj = r, j
        if bj is not None and best > 0.6:
            used[bj] = True
            pairs.append([[i], [bj], best])
        else:
            pairs.append([[i], None, 0.0])
    merged = []
    for pr in pairs:
        if merged and pr[1] is not None and merged[-1][1] is not None:
            a1, a2 = rs[merged[-1][0][-1]], rs[merged[-1][1][-1]]
            b1, b2 = rs[pr[0][0]], rs[pr[1][0]]
            if 0 <= b1["s"] - a1["e"] < 10 and 0 <= b2["s"] - a2["e"] < 10:
                merged[-1][0].extend(pr[0]); merged[-1][1].extend(pr[1])
                continue
        merged.append(pr)
    # 续段：材料中间有 ~2 s 停顿时，第一遍/第二遍都会被切成两半，而只有前半段能配上对。
    # 规则：配好的一对 (A1,B1)，若 A1 结束后 3 s 内有个落单的 A2，B1 结束后 3 s 内也有个落单的 B2，且 A2≈B2 → 并进去；再往后紧挨着的落单段也一起并
    used = [False] * len(rs)
    for pr in merged:
        if pr[1] is not None:
            for side in (0, 1):
                for k in pr[side]:
                    used[k] = True
    def nxt(end, limit):
        c = [k for k in range(len(rs)) if not used[k] and 0 <= rs[k]["s"] - end < limit]
        return c[0] if c else None
    for pr in merged:
        if pr[1] is None:
            continue
        while True:
            a2 = nxt(rs[pr[0][-1]]["e"], 3.0)
            b2 = nxt(rs[pr[1][-1]]["e"], 3.0) if a2 is not None else None
            if a2 is None or b2 is None or difflib.SequenceMatcher(None, toks(rs[a2]["text"]), toks(rs[b2]["text"])).ratio() < 0.5:
                break
            used[a2] = used[b2] = True
            pr[0].append(a2); pr[1].append(b2)
            # 第二遍后半被切得更碎的情况：紧挨着的落单段并入第二遍
            while True:
                b3 = nxt(rs[pr[1][-1]]["e"], 2.5)
                if b3 is None or rs[b3]["ntok"] < 4:
                    break
                used[b3] = True; pr[1].append(b3)
    out_ = []
    for pr in merged:
        if pr[1] is None and used[pr[0][0]]:
            continue  # 落单段已经被并入某一对的续段
        out_.append(pr)
    merged = out_
    # 独白整段配不上对的情况（2009 志愿者讲话）：第一遍、第二遍各自被切成好几个落单段，单段对单段相似度都不够 0.6。
    # 做法：紧跟在前一个落单段后面（间隔 < 3.5 s）、且不是在重复前一段开头的落单段，先并成一个整段；再拿整段和后面的整段配对。
    def concat_text(parts):
        return " ".join(rs[k]["text"] for k in parts)
    merged = [pr for pr in merged if pr[1] is not None]  # 配好对的保留；落单段下面按整段重新归并
    runs, used3 = [], [False] * len(rs)
    for k in range(len(rs)):
        if not used[k] and not used3[k]:
            used3[k] = True
            run = [k]
            while True:
                nxts = [j for j in range(len(rs)) if not used[j] and not used3[j] and 0 <= rs[j]["s"] - rs[run[-1]]["e"] < 3.5]
                if not nxts:
                    break
                j = min(nxts, key=lambda j: rs[j]["s"])
                head = toks(rs[run[0]]["text"])[:30]
                repeat = rs[j]["ntok"] >= 4 and difflib.SequenceMatcher(None, head, toks(rs[j]["text"])).ratio() > 0.5
                if repeat:
                    break  # 新的一段材料开始了（同一材料两遍间隔只有 2–3 s，只能靠"像不像开头"区分）
                used3[j] = True; run.append(j)
            runs.append(run)
    used4 = [False] * len(runs)
    for u, run in enumerate(runs):
        if used4[u] or len(run) < 2:
            continue
        s_text = toks(concat_text(run))
        for v in range(u + 1, len(runs)):
            if used4[v] or len(runs[v]) < 1:
                continue
            if rs[runs[v][0]]["s"] - rs[run[-1]]["e"] > 20:
                break
            r = difflib.SequenceMatcher(None, s_text, toks(concat_text(runs[v]))).ratio()
            if r > 0.55:
                used4[u] = used4[v] = True
                merged.append([list(run), list(runs[v]), r])
                break
    for u, run in enumerate(runs):
        if not used4[u]:
            merged.append([list(run), None, 0.0])
    if os.environ.get("SEG_DEBUG"):
        for u, run in enumerate(runs):
            print("   run", u, [(round(rs[k]["start"], 1), rs[k]["ntok"]) for k in run], "paired" if used4[u] else "single")
    merged.sort(key=lambda pr: rs[pr[0][0]]["s"])
    return merged


def whole(rs, parts):
    """一个朗读段的几部分合成一个：{start,end,text,ntok,num}"""
    ps = [rs[i] for i in parts]
    text = " ".join(p["text"] for p in ps)
    return {"start": ps[0]["start"], "end": ps[-1]["end"], "text": text, "ntok": len(toks(text)), "num": ps[0]["num"], "nsp": max(p.get("nsp", 0) for p in ps)}


MATCH_PROMPT = """下面是某年北京中考英语听力录音里若干段材料的原文（每段读两遍，这里给一遍），以及试卷上的一组题目。请判断这组题目对应哪一段材料。只输出 JSON：{{"idx": 材料编号, "why": "一句话依据，引用原文里的短语"}}
材料：
{texts}

题目：
{qs}"""


def match_group(rest, g, used):
    """题组 → 朗读段下标。先本地匹配（题目+选项里的实词在哪段原文里命中最多），明显领先就直接用；否则 GLM 判断 + 本地校验，校验不过返回 None"""
    cand = [k for k in range(len(rest)) if k not in used]
    if not cand:
        return None, ""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from build_items_voa import glm
    import scoring as S
    GENERIC = set("""what which who whom whose when where why how many much about think want like going know tell says said time kind does
                   learn talk mean mainly probably main idea conversation speaker speakers dialogue passage text listen boy girl man woman
                   students student teacher mom dad mother father people kids child children going do get got make made""".split())
    words = [w for w in S.norm_tokens(" ".join(q["q"] + " " + " ".join(q["options"]) for q in g["questions"])) if w not in S._STOP]
    spec = [w for w in words if w not in GENERIC and len(w) >= 3]

    # 短词必须完全相同（buy 不能算命中 boy），长词才允许模糊（识别错一两个字母）
    def eq(w, t):
        return w == t or (len(w) >= 5 and S.words_equal(w, t))

    def hits_of(k, ws):
        tt = set(S.norm_tokens(rest[k][0]["text"]))
        return [w for w in ws if any(eq(w, t) for t in tt)]
    ranked = sorted(((len(hits_of(k, spec)), k) for k in cand), reverse=True)
    if ranked[0][0] >= 2 and (len(ranked) == 1 or ranked[0][0] >= ranked[1][0] + 2):
        return ranked[0][1], "本地匹配：命中 %d 个题目实词" % ranked[0][0]
    qs = "\n".join("%d. %s %s" % (q["num"], q["q"], " / ".join("%s. %s" % ("ABC"[i], o) for i, o in enumerate(q["options"]))) for q in g["questions"])
    for attempt in range(3):
        try:
            out = glm([{"role": "user", "content": MATCH_PROMPT.format(texts="\n\n".join("[%d] %s" % (k, rest[k][0]["text"][:700]) for k in cand), qs=qs)}], temperature=0.0, max_tokens=300)
            j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
            k = int(j.get("idx", -1))
            if k in cand:
                break
        except Exception as e:
            k = -1
    else:
        return None, ""
    # 本地校验：原文里至少能找到 2 个题目里的词，且其中至少 1 个是"有辨识度"的实词（不是 want/what 这类哪儿都有的词）
    opt_words = S.norm_tokens(" ".join(o for q in g["questions"] for o in q["options"]))

    def check(k):
        hits = hits_of(k, words)
        strong = [w for w in hits if w not in GENERIC and len(w) >= 3]
        weak_ok = len(strong) == 1 and len(strong[0]) >= 4 and any(S.words_equal(strong[0], t) for t in opt_words)
        return (len(hits) >= 2 and strong) or weak_ok, len(hits)
    if check(k)[0]:
        return k, j.get("why", "")
    print("   !! Q%s 匹配到 [%d] 但内容词几乎不重合（hits=%d）" % (g["qnums"], k, check(k)[1]))
    # 兜底：本地命中最多的那几段里（允许并列），只有一段能通过校验就用它（2009 第 5 题：录音只说 "I'd like a T-shirt"，和另一段的 "buy" 并列 1 个命中）
    top = ranked[0][0]
    if top >= 1:
        ok = [k for h, k in ranked if h == top and check(k)[0]
              and not (len(g["questions"]) == 1 and rest[k][0]["ntok"] > 40 and rest[k][0]["end"] - rest[k][0]["start"] > 25)]  # 单题的对话都很短，长独白里的命中是巧合
        if len(ok) == 1:
            return ok[0], "本地兜底匹配：命中 %d 个题目实词" % check(ok[0])[1]
    return None, ""


def is_monologue(text):
    """独白：问号很少、第一人称很多"""
    import scoring as S
    tk = S.norm_tokens(text)
    n = max(1, len(tk))
    return text.count("?") / n < 0.012 and sum(1 for w in tk if w in ("i", "im", "id", "ill", "ive", "my", "me")) / n > 0.08


def cut(src, start, end, dst):
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-ss", "%.2f" % max(0, start - 0.2), "-to", "%.2f" % (end + 0.4),
                           "-i", src, "-ac", "1", "-ar", "22050", "-b:a", "40k", "-af", "afade=t=in:d=0.05,afade=t=out:st=%.2f:d=0.1" % (end + 0.4 - max(0, start - 0.2) - 0.1),
                           dst])


def main():
    args = sys.argv[1:]
    only = int(args[args.index("--year") + 1]) if "--year" in args else None
    dry = "--dry" in args
    papers = {int(p["year"]): p for p in json.load(open(os.path.join(ROOT, "content", "papers_bj.json"), encoding="utf-8"))}
    assets = json.load(open(OUT_J, encoding="utf-8")) if os.path.exists(OUT_J) else []
    mp3s = {int(os.path.basename(f)[:4]): f for f in os.listdir(AUD) if re.match(r"\d{4}", f) and f.lower().endswith(".mp3")}
    for year, p in sorted(papers.items()):
        if only and year != only:
            continue
        f = mp3s.get(year)
        if not f:
            print(year, "no mp3"); continue
        trfile = os.path.join(TR, os.path.basename(f)[:-4] + ".json")
        if not os.path.exists(trfile):
            print(year, "no transcript"); continue
        tr = json.load(open(trfile, encoding="utf-8"))
        if tr.get("mode") != "utterances":
            print(year, "transcript is", tr.get("mode", "old"), "→ skip"); continue
        src = os.path.join(AUD, f)
        rs = readings(tr)
        pairs = []
        for fp, sp, sim in pair_up(rs):
            a = whole(rs, fp)
            b = whole(rs, sp) if sp else None
            if b is None and (a["ntok"] < 8 or a["end"] - a["start"] < 10 or a.get("nsp", 0) >= 0.5):
                continue  # 很短/很明显是幻觉的单遍 = 中文导语（真题每段材料读两遍，真材料很少只读一遍）
            pairs.append((a, b, sim))
        groups = list(p["groups"])
        # 图片题（没有图片，不用）：以 Number one / 一 开头、很短的配对，最多 n 对（n = 第一个题组的题号 - 1）。
        # 不能按位置取前 n 对：2009 的 "Number one" 没配上对，按位置取会把第 5 题的对话当成图片题吃掉
        n_pic = max(0, p["groups"][0]["qnums"][0] - 1)
        NUMHEAD = re.compile(r"^(number\s+)?(one|two|three|four|five|six|seven|eight|nine)\b|^(一|二|三|四|五)\s*(小题|听|第)|^di\s*yi|^number\s+\d")
        pic_cand = [x for x in pairs[:n_pic + 2] if x[0]["ntok"] <= 20 and NUMHEAD.match(x[0]["text"].lower())]
        if pic_cand:
            picture = pic_cand[:n_pic]
            rest = [x for x in pairs if all(x is not q for q in picture)]
        else:  # 兜底：录音里最前面的 n 对、都很短
            first = pairs[:n_pic]
            if n_pic and len(first) == n_pic and all(x[0]["ntok"] <= 20 for x in first):
                picture, rest = first, pairs[n_pic:]
            else:
                picture = []
                rest = list(pairs)
        # 末尾多出来的朗读段 = “听对话记录关键信息”的表格题等（试卷解析里没有题组），保留做转述/朗读材料
        # 题组 ↔ 朗读段：按内容对应（录音顺序不一定和试卷顺序一致，2014 就有一段独白插在前面）
        used, assign = set(), []
        assets = [x for x in assets if x["year"] != year]  # 这一年的旧资产先清掉（不然上一次切出来、这次已丢弃的段会残留）
        for g in groups:
            if not g.get("questions"):
                continue
            k, why = match_group(rest, g, used)
            if k is None:
                print("   !! 没找到对应朗读段 Q%s" % g["qnums"]); continue
            used.add(k); assign.append((k, g, why))
        # 剩下的朗读段：紧跟在某个题组后面、内容又相似的 = 那段第二遍被静音切碎的碎片，不要；太短的（幻觉/中文导语）也不要
        extra = []
        for k in range(len(rest)):
            if k in used:
                continue
            a0 = rest[k][0]
            frag = any(rest[u][0]["start"] <= a0["start"] <= rest[u][0]["end"] + 8 and rest[u][0]["start"] <= a0["start"]
                       and difflib.SequenceMatcher(None, rest[u][0]["text"], a0["text"]).ratio() > 0.5 for u in used) or \
                any(rest[j][0]["ntok"] > a0["ntok"] * 1.6 and 0 <= a0["start"] - rest[j][0]["start"] < 150 and j != k
                    and is_frag(a0["text"], rest[j][0]["text"]) for j in range(len(rest)))  # 某段第二遍被切碎的碎片（2010 g98）
            if frag or a0["ntok"] < 20 or a0["end"] - a0["start"] < 15 or is_junk(a0["text"], COMMON) \
                    or re.search(r"listening test|chinese listening|english listening", a0["text"].lower()):  # 试音导语（2010 g95）
                print("   -- 丢弃 [%d] %.0fs %dw %s" % (k, a0["start"], a0["ntok"], a0["text"][:50]))
                continue
            extra.append(k)
        for k in extra:
            groups.append({"qnums": [90 + len(groups)], "kind": "monologue" if is_monologue(rest[k][0]["text"]) else "dialogue", "header": "听对话，记录关键信息", "questions": [], "bad": []})
            assign.append((k, groups[-1], ""))
        print("== %d: readings=%d pairs=%d picture=%d rest=%d  groups=%d" % (year, len(rs), len(pairs), len(picture), len(rest), len(groups)))
        for k, g, why in assign:
            a, b, r = rest[k]
            main_, other = (a, b) if (not b or a["ntok"] >= b["ntok"]) else (b, a)
            name = "bj%d_g%d.mp3" % (year, g["qnums"][0])
            if not dry:
                os.makedirs(OUT_A, exist_ok=True)
                cut(src, main_["start"], main_["end"], os.path.join(OUT_A, name))
            assets = [x for x in assets if x["id"] != name[:-4]]
            assets.append({"id": name[:-4], "year": year, "qnums": g["qnums"], "group_kind": g.get("kind", "dialogue"), "file": os.path.join(OUT_A, name),
                           "src": src, "start": round(main_["start"], 2), "end": round(main_["end"], 2), "duration": round(main_["end"] - main_["start"], 1),
                           "text": main_["text"], "words": main_["ntok"], "repeat_sim": round(r, 2), "second_text": other["text"] if other else ""})
            print("   %s Q%s %5.1f-%6.1f %5.1fs %3dw sim=%.2f %s | %s%s" % (name[:-4], g["qnums"], main_["start"], main_["end"], main_["end"] - main_["start"], main_["ntok"], r, g.get("kind", "")[:4], main_["text"][:60], "" if b else "  (single)"))
            if why:
                print("        ↳ %s" % why)
    if not dry:
        json.dump(assets, open(OUT_J, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("assets:", len(assets))


if __name__ == "__main__":
    main()
