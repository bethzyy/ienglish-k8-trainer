# -*- coding: utf-8 -*-
"""中考听说训练机 v2 服务端
python server.py [port]   （默认 8766）
"""
import os, sys, json, time, sqlite3, subprocess, tempfile, threading, re, io, wave, shutil
import urllib.request, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import scoring as S

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
CONTENT = os.path.join(ROOT, "content")
REQLOG = os.path.join(CONTENT, "_requests.log")
ITEMS_FILE = os.path.join(CONTENT, "items.json")
PAPERS_FILE = os.path.join(CONTENT, "papers.json")
DB = os.path.join(ROOT, "data_v2.db")
WHISPER_MODEL = os.environ.get("TRAINER_WHISPER", "small.en")

GLM = {
    "url": "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions",
    "key": open(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt", encoding="utf-8").read().strip(),
    "model": "glm-5.4",
}


def glm(messages, temperature=0.3, max_tokens=1200, timeout=25):
    body = json.dumps({"model": GLM["model"], "messages": messages,
                       "temperature": temperature, "max_tokens": max_tokens}).encode()
    req = urllib.request.Request(GLM["url"], data=body, headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + GLM["key"]})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode())
    return data["choices"][0]["message"]["content"].strip()


def glm_json(prompt, timeout=25):
    """要 GLM 返回 JSON；失败抛异常由调用方兜底。"""
    out = glm([{"role": "system", "content": "你是北京中考英语听说机考的阅卷老师，只输出 JSON，不要解释。"},
               {"role": "user", "content": prompt}], temperature=0.1, max_tokens=900, timeout=timeout)
    m = re.search(r"\{.*\}", out, re.S)
    return json.loads(m.group(0) if m else out)


# ---------------- 数据库 ----------------
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS attempts(
          id INTEGER PRIMARY KEY, type TEXT, item_id TEXT, mode TEXT DEFAULT 'practice',
          exam_id TEXT, transcript TEXT, answer TEXT, result TEXT, score REAL, full REAL,
          duration REAL, created_at REAL);
        CREATE INDEX IF NOT EXISTS ix_attempts_time ON attempts(created_at);
        CREATE TABLE IF NOT EXISTS wrong(
          type TEXT, item_id TEXT, wrong_count INTEGER DEFAULT 0, right_count INTEGER DEFAULT 0,
          status TEXT DEFAULT 'open', last_at REAL, PRIMARY KEY(type, item_id));
        CREATE TABLE IF NOT EXISTS exams(
          id INTEGER PRIMARY KEY, created_at REAL, result TEXT);
        """)


def day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


# ---------------- 内容 ----------------
TYPES = ["choice", "qa", "retell", "read", "gkrecord", "gkretell", "gkqa"]
ITEMS = {t: [] for t in TYPES}
PAPERS = []
_MTIME = {}


def load_content(force=False):
    """items.json / papers.json 改了就自动重新加载（按文件修改时间），不用重启服务。"""
    global PAPERS
    changed = force
    for f in (ITEMS_FILE, PAPERS_FILE):
        m = os.path.getmtime(f) if os.path.exists(f) else 0
        if _MTIME.get(f) != m:
            _MTIME[f] = m
            changed = True
    if not changed:
        return
    try:
        if os.path.exists(ITEMS_FILE):
            data = json.load(open(ITEMS_FILE, encoding="utf-8"))
            new = {t: [] for t in TYPES}
            for it in data:
                if it.get("type") in new:
                    new[it["type"]].append(it)
            ITEMS.update(new)
            global BY_ID
            BY_ID = {t: {it["id"]: it for it in ITEMS[t]} for t in ITEMS}
        if os.path.exists(PAPERS_FILE):
            PAPERS = json.load(open(PAPERS_FILE, encoding="utf-8"))
        print("[content] loaded items: %s  papers: %d" % ({t: len(v) for t, v in ITEMS.items()}, len(PAPERS)), flush=True)
    except Exception as e:
        print("[content] load failed:", e, flush=True)


load_content(True)


def pick_items(t, count=5, topic=None, exclude=(), bygroup=False, read_id=None, prefer=None):
    """抽题：选择题按题组整组抽（同一段录音的几道题一起出），其余按题抽；听后回答 bygroup=True 时按对话段抽（官方结构）；read_id 按短文抽（高考回答问题）。"""
    import random
    pool = [it for it in ITEMS.get(t, []) if it.get("status", "ready") == "ready"
            and it["id"] not in exclude and (not topic or it.get("topic") == topic) and (not read_id or it.get("read_id") == read_id)]
    random.shuffle(pool)
    if prefer == "bj":  # 模拟考：北京真题优先（先排北京的，其余在后；同层内保持随机顺序）
        pool.sort(key=lambda x: 0 if "北京" in x.get("source", "") else 1)
    if t == "choice":
        groups, seen, out = [], set(), []
        for it in pool:
            g = it.get("group") or it["id"]
            if g in seen:
                continue
            seen.add(g)
            groups.append([x for x in ITEMS[t] if (x.get("group") or x["id"]) == g and x.get("status", "ready") == "ready" and x["id"] not in exclude])
        random.shuffle(groups)
        if prefer == "bj":
            groups.sort(key=lambda g: 0 if "北京" in g[0].get("source", "") else 1)
        for g in groups:
            out.extend(sorted(g, key=lambda x: x["id"]))
            if len(out) >= count:
                break
        return out
    if t != "choice" and bygroup:
        # bygroup="same"：全部来自同一段（高考回答问题：同一篇短文的 3 问）
        groups = {}
        for it in pool:
            groups.setdefault(it.get("group") or it.get("read_id") or it["id"], []).append(it)
        gl = list(groups.values())
        random.shuffle(gl)
        if prefer == "bj":
            gl.sort(key=lambda g: 0 if "北京" in g[0].get("source", "") else 1)
        if bygroup == "same":
            big = [g for g in gl if len(g) >= count]
            g = random.choice(big) if big else gl[0]
            return sorted(g, key=lambda x: x["id"])[:count]
        # 模拟考的官方结构：5 段对话共 6 问，其中一段 2 问（每段对话只播一次两遍，两问接着答）
        two = next((g for g in gl if len(g) >= 2), None)
        out = []
        for g in gl:
            take = 2 if (g is two and len(out) + 2 <= count) else 1
            out.extend(sorted(g, key=lambda x: x["id"])[:take] if take == 2 else [random.choice(g)])
            if len(out) >= count:
                break
        return out[:count]
    return pool[:count]


# ---------------- 识别 ----------------
_W = None
_W_LOCK = threading.Lock()


def whisper():
    global _W
    with _W_LOCK:
        if _W is None:
            import fastwhisper  # 含本机提速补丁：短录音不再补齐 30 秒窗口
            _W = fastwhisper.load_model(WHISPER_MODEL)
        return _W


def audio_rms(wav_path):
    import array
    with wave.open(wav_path, "rb") as w:
        n = w.getnframes()
        raw = w.readframes(n)
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    if not a:
        return 0.0
    return (sum(x * x for x in a) / len(a)) ** 0.5


BAD_WORDS = re.compile(r"\b(fuck\w*|shit\w*|bitch\w*|cunt\w*|dick\w*|asshole\w*|bastard\w*|nigg\w*|penis|vagina)\b", re.I)


def _nw(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def clean_asr(t, words):
    """whisper 对噪音的两种幻觉：① 同一个短语循环（"Please, I can." ×N）→ 当作没识别到；② 冒脏词 → 打码（小孩在看）"""
    ws = [_nw(w["w"]) for w in words]
    if len(ws) >= 6:
        for p in range(1, 7):
            head = ws[:p]
            i = p
            while ws[i:i + p] == head:
                i += p
            if i >= 3 * p and i >= 0.8 * len(ws):
                return "", [], "loop:" + " ".join(w["w"].strip() for w in words[:p])
    if BAD_WORDS.search(t):
        for w in words:
            if BAD_WORDS.search(w["w"]):
                w["w"] = "***"
        t = BAD_WORDS.sub("***", t)
    return t, words, ""


def transcribe(audio_bytes):
    """任意浏览器音频 → {text, words[{w,s,e}], dur, rms, silent}"""
    tmp = tempfile.mktemp(suffix=".bin")
    dst = tmp + ".wav"
    with open(tmp, "wb") as f:
        f.write(audio_bytes)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-ac", "1", "-ar", "16000", dst], check=True)
    os.remove(tmp)
    rms = audio_rms(dst)
    with wave.open(dst, "rb") as w:
        dur = w.getnframes() / w.getframerate()
    try:
        dbg = os.path.join(os.environ.get("TEMP", "."), "trainer_debug")
        os.makedirs(dbg, exist_ok=True)
        shutil.copyfile(dst, os.path.join(dbg, "last.wav"))
    except Exception:
        pass
    if rms < 600 or dur < 0.5:
        os.remove(dst)
        return {"text": "", "words": [], "dur": round(dur, 1), "rms": round(rms), "silent": True}
    # 温度只给两档：默认 5 档回退在噪声录音上会把一次识别拖成 5 次；不让后一段依赖前一段，避免幻觉传染
    # 长录音（转述/朗读可达 2 分钟）用 beam 2 换速度：实测 small.en beam5 约 1.9 倍实时，2 分钟要等 1 分钟
    beam = 5 if dur <= 15 else (2 if dur <= 40 else 1)
    segs, _ = whisper().transcribe(dst, language="en", beam_size=beam, vad_filter=True, word_timestamps=True, temperature=[0.0, 0.2],
                                   condition_on_previous_text=False,
                                   initial_prompt="A student is answering questions in an English listening and speaking test.")
    words, text = [], []
    for s in segs:
        for wd in (s.words or []):
            words.append({"w": wd.word, "s": round(wd.start, 2), "e": round(wd.end, 2)})
        text.append(s.text.strip())
    nsp = [round(float(s.no_speech_prob), 2) for s in segs]
    os.remove(dst)
    t = " ".join(text).strip()
    print("[asr] rms=%.0f dur=%.1fs words=%d no_speech=%s text=%r" % (rms, dur, len(words), nsp[:4], t[:100]), flush=True)
    # whisper 对纯噪音偶尔“编词”：词很少且 no_speech 高 → 当作没识别到
    if words and len(words) <= 3 and nsp and sum(nsp) / len(nsp) > 0.6:
        t = ""
    t, words, why = clean_asr(t, words)
    if why:
        print("[asr] hallucination dropped: %s" % why, flush=True)
    return {"text": t, "words": words, "dur": round(dur, 1), "rms": round(rms), "silent": not t}


# ---------------- 评分 ----------------
def grade_read(item, tr, words, duration):
    r = S.align_reading(item["text"], tr, words, duration)
    if not tr.strip():
        return {"unrecognized": True, "transcript": tr, "msg": "没识别到英语内容，请靠近麦克风、读大声一点再试。"}
    try:
        fb = glm([{"role": "user", "content":
                   "你是中考英语听说机考的评分老师。学生朗读下面短文，这是语音识别结果。\n"
                   f"原文：{item['text']}\n识别：{tr}\n"
                   f"指标：完整度 {r['coverage']:.0%}，漏读/读错：{', '.join(r['missed'][:12]) or '无'}，"
                   f"语速 {r['wpm']} 词/分，长停顿 {r['pauses3']} 处。\n"
                   "要求：只看漏读/读错的词，不要评价数字格式或拼写差异；用 2 句中文、以鼓励为主，"
                   "指出最该改进的 1–2 个具体词；不要罗列分数。"}],
                  temperature=0.5, max_tokens=200, timeout=20)
    except Exception:
        fb = ""
    r["feedback"] = fb
    r["transcript"] = tr
    return r


def meaningful_keywords(item):
    """只由代词/问题里已有的词组成的关键词组不算要点：
    "What color is Frank's computer?" 不该要求学生说出 it / computer —— 说 "Blue" 就该给满分（宁可多给分）。"""
    try:
        q = {S._stem(w) for w in S.norm_tokens(item.get("question", ""))}
    except Exception:
        return item["keywords"]

    def content(g):
        return [w for w in S.norm_tokens(" ".join(g)) if w not in S._STOP]
    kws = item["keywords"]
    # 1) 只由虚词/代词组成的组（in / at、his / he）不算要点——有实词组时去掉（纯数字组算实词）
    has_c = [bool(content(g)) or any(ch.isdigit() for x in g for ch in (x or "")) for g in kws]
    if any(has_c):
        kws = [g for g, h in zip(kws, has_c) if h] or kws
    # 2) 实词全部在问题里出现过的组也不算要点（his / the boy's → boy 在问题里）
    out = []
    for g in kws:
        c = content(g)
        if c and all(S._stem(w) in q for w in c):
            continue
        out.append(g)
    return out or kws


def grade_qa(item, tr, strict=False):
    if not tr.strip():
        return {"unrecognized": True, "transcript": tr, "msg": "没识别到英语内容，请靠近麦克风、读大声一点再试。"}
    r = S.score_qa_local(meaningful_keywords(item), tr)
    notes = []
    try:
        j = glm_json(
            "听后回答题。问题：%(q)s\n原文：%(t)s\n参考答案：%(a)s\n学生口头回答（识别）：%(s)s\n"
            "请判断：1) hits: 学生答对的关键信息（中文短语数组）；2) missing: 漏掉的关键信息（中文短语数组）；"
            "3) issues: 时态/人称/结构问题数组（中文，每条 ≤15 字，没有就空数组；"
            "注意：短语回答和完整句子都算对，首字母大小写、标点、数字格式、缩写展开都不算问题）；"
            "4) score2: 0、1 或 2（关键信息完整=2，部分=1，没有=0）。\n"
            '输出格式：{"hits":[],"missing":[],"issues":[],"score2":1}' % {"q": item["question"], "t": item["text"],
                                                                             "a": " / ".join(item["ref_answers"]), "s": tr})
        r["hits_cn"], r["missing_cn"], r["issues"] = j.get("hits", []), j.get("missing", []), j.get("issues", [])
        s2 = j.get("score2")
        # 以本地关键词为准，GLM 只在“明显更严/更松”时纠偏：两者相差 1 分且 GLM 给出 missing 为空 → 采信 GLM
        if isinstance(s2, int) and abs(s2 - r["score"]) == 1 and (s2 > r["score"]) == (not r["missing_cn"]):
            r["score"] = s2
    except Exception as e:
        r["glm_error"] = str(e)[:80]
    r["band"] = S.band(r["score"], 2)
    if strict:
        r["score"] = max(0, r["score"] - 0.25 * len(r.get("issues", [])))
        r["score"] = round(r["score"], 2)
        r["band"] = S.band(r["score"], 2)
    r["transcript"] = tr
    r["ref_answers"] = item["ref_answers"]
    return r


def grade_retell(item, tr, words, duration, full=10):
    if not tr.strip():
        return {"unrecognized": True, "transcript": tr, "msg": "没识别到英语内容，请靠近麦克风、读大声一点再试。"}
    pts = item["points"]
    loc = S.score_retell_local(pts, item.get("opening", ""), tr)
    try:
        j = glm_json(
            "听后转述题（10 分）。独白原文：%(t)s\n开头句：%(o)s\n要点清单（id: 要点）：\n%(p)s\n\n学生转述（识别）：%(s)s\n"
            "请判断：1) opening: 学生是否说出开头句（允许小差异）true/false；2) hit_ids: 命中的要点 id 数组（同义替换算命中）；"
            "3) extras: 导图之外、与原文一致的正确补充信息条数（整数）；4) sentence_ratio: 用完整句子表达的要点比例（0~1，小数）；"
            "5) issues: 人称/时态/语法问题数组（中文，每条 ≤15 字，最多 4 条）；6) comment: 一句中文总评（≤40 字）。\n"
            '输出：{"opening":true,"hit_ids":[1,2],"extras":1,"sentence_ratio":0.9,"issues":[],"comment":""}'
            % {"t": item["text"], "o": item.get("opening", ""), "p": "\n".join("%d: %s" % (p["id"], p["text"]) for p in pts), "s": tr})
        opening_hit = bool(j.get("opening", loc["opening_hit"])) or loc["opening_hit"]
        # 命中的要点 = GLM 判定 ∪ 本地关键词判定（宁可多给分，不把说对的要点判成漏）
        hit_ids = sorted({str(h) for h in j.get("hit_ids", []) if str(h) in {str(p["id"]) for p in pts}} | {str(x) for x in loc["hit_ids"]},
                         key=lambda x: int(x) if x.isdigit() else 0)
        if all(str(p["id"]).isdigit() for p in pts):
            hit_ids = [int(x) for x in hit_ids]
        extras = max(0, min(2, int(j.get("extras", 0))))
        sr = max(0.0, min(1.0, float(j.get("sentence_ratio", 1.0))))
        issues = j.get("issues", [])[:4]
        comment = j.get("comment", "")
    except Exception as e:
        opening_hit, hit_ids, extras, sr, issues, comment = loc["opening_hit"], loc["hit_ids"], 0, 1.0, [], ""
        r0 = {"glm_error": str(e)[:80]}
    h = len(hit_ids) / len(pts) if pts else 0
    content_score = 1.0 * (1 if opening_hit else 0) + 3.5 * h + 1.5 * min(1, extras / 2)
    lang = 4.0 - 0.6 * (1 - sr) * 4 - 0.3 * min(len([i for i in issues if ("人称" in i or "时态" in i)]), 3)
    lang = max(0.0, lang)
    # 流利度：长停顿/重复沿用朗读的算法
    fl = S.align_reading(item["text"], tr, words, duration)
    lang = max(0.0, lang - 0.1 * fl["pauses3"] - 0.2 * fl["repeats"])
    # 没说出要点就没有语言分：语言分按要点覆盖率封顶（命中 ≥50% 才给全），防止“Okay. Yeah.”这类噪声拿到分
    lang = lang * (1.0 if h >= 0.5 else max(0.0, h * 2))
    score = round((content_score + lang) * full / 10.0, 1)
    missed_pts = [p["text"] for p in pts if str(p["id"]) not in {str(x) for x in hit_ids}]
    return {"opening_hit": opening_hit, "hit_ids": hit_ids, "missed_points": missed_pts, "h": round(h, 2),
            "extras": extras, "sentence_ratio": round(sr, 2), "issues": issues, "comment": comment,
            "content_score": round(content_score, 1), "lang_score": round(lang, 1),
            "wpm": fl["wpm"], "pauses3": fl["pauses3"], "repeats": fl["repeats"], "duration": round(duration or 0, 1),
            "score": score, "full": full, "band": S.band(score, full), "transcript": tr}


def grade_record(item, mine):
    """高考听后记录：4 个空，每空 1.5 分；拼写必须正确（大小写不敏感，数字/英文数字等价）。
    宁可多给分：答全了上下文也算对（空是 driver，学生写 taxi driver；空是 7th，写 7th Street），表格里配的 alts 也算对。"""
    def norm(s):
        return " ".join(S.norm_tokens(s or ""))
    answers = item.get("answers", [])
    blanks = [c for row in (item.get("table") or {}).get("rows", []) for c in row if isinstance(c, dict) and c.get("blank")]
    cells, sc = [], 0.0
    for i, ans in enumerate(answers):
        m = (mine[i] if i < len(mine) else "") or ""
        nm, na = norm(m), norm(ans)
        alts = (blanks[i].get("alts") if i < len(blanks) and blanks[i].get("alts") else []) or []
        ok = bool(nm) and (nm == na or any(nm == norm(a) for a in alts)
                           or ((nm.startswith(na + " ") or nm.endswith(" " + na)) and len(nm.split()) - len(na.split()) <= 2))
        sc += 1.5 if ok else 0
        cells.append({"mine": m, "answer": ans, "correct": ok})
    score = round(sc, 1)
    return {"cells": cells, "mine": [(mine[i] if i < len(mine) else "") or "" for i in range(len(answers))], "answers": answers,
            "score": score, "full": 6.0, "band": S.band(score, 6.0), "transcript": ""}


def grade(req):
    t, item_id = req["type"], req["item_id"]
    item = BY_ID.get(t, {}).get(item_id)
    if not item:
        return {"error": "unknown item"}
    tr, words, dur = req.get("transcript", ""), req.get("words"), req.get("duration", 0)
    if t == "choice":
        ans = (req.get("answer") or "").strip().upper()[:1]
        ok = ans == item["answer"].strip().upper()[:1]
        return {"correct": ok, "answer": item["answer"], "score": 1.5 if ok else 0, "full": 1.5,
                "band": "优秀" if ok else "待加强", "explain": item.get("explain", ""), "text": item.get("text", "")}, item
    if t == "read":
        return grade_read(item, tr, words, dur), item
    if t == "qa":
        return grade_qa(item, tr, strict=req.get("mode") == "exam"), item
    if t == "retell":
        return grade_retell(item, tr, words, dur), item
    if t == "gkretell":
        return grade_retell(item, tr, words, dur, full=9), item
    if t == "gkqa":
        return grade_qa(item, tr, strict=req.get("mode") == "exam"), item
    if t == "gkrecord":
        return grade_record(item, req.get("answers") or []), item
    return {"error": "bad type"}, item


def record(req, res, item):
    t = req["type"]
    with db() as con:
        con.execute("INSERT INTO attempts(type,item_id,mode,exam_id,transcript,answer,result,score,full,duration,created_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (t, req["item_id"], req.get("mode", "practice"), req.get("exam_id"), req.get("transcript", ""),
                     req.get("answer", ""), json.dumps(res, ensure_ascii=False), res.get("score", 0), res.get("full", 0),
                     req.get("duration", 0), time.time()))
        if res.get("unrecognized"):
            return
        if t == "choice":
            good = res["correct"]
            full = 1.5
        else:
            good = (res.get("score", 0) / res["full"]) >= 0.72 if res.get("full") else False
            full = res["full"]
        con.execute("INSERT INTO wrong(type,item_id,wrong_count,right_count,status,last_at) VALUES(?,?,?,?,'open',?)"
                    " ON CONFLICT(type,item_id) DO UPDATE SET wrong_count=wrong_count+?, right_count=right_count+?,"
                    " last_at=?, status=CASE WHEN ? >= 1 AND right_count+? >= 2 THEN 'mastered' ELSE status END",
                    (t, req["item_id"], 0 if good else 1, 1 if good else 0, time.time(), 0 if good else 1, 1 if good else 0,
                     time.time(), 0 if good else 1, 1 if good else 0))


def stats():
    now = time.time()
    today0 = time.mktime(time.strptime(day(now), "%Y-%m-%d"))
    with db() as con:
        rows = con.execute("SELECT type,score,full,created_at,result FROM attempts WHERE created_at>? ORDER BY created_at", (now - 30 * 86400,)).fetchall()
        wrong = con.execute("SELECT type,item_id,status FROM wrong").fetchall()
    by_type = {t: {"count": 0, "recent": [], "avg": 0} for t in ("choice", "qa", "retell", "read")}
    days = set()
    today = {"count": 0, "choice": 0, "qa": 0, "retell": 0, "read": 0}
    for r in rows:
        try:
            res = json.loads(r["result"])
        except Exception:
            continue
        if res.get("unrecognized"):
            continue
        d = day(r["created_at"])
        days.add(d)
        if r["created_at"] >= today0:
            today["count"] += 1
            today[r["type"]] = today.get(r["type"], 0) + 1
        if r["type"] in by_type:
            pct = (r["score"] / r["full"] * 100) if r["full"] else 0
            by_type[r["type"]]["recent"].append(round(pct))
    for t, v in by_type.items():
        v["recent"] = v["recent"][-10:]
        v["count"] = len(v["recent"])
        v["avg"] = round(sum(v["recent"]) / len(v["recent"])) if v["recent"] else 0
    # 连续天数
    streak = 0
    d = day(now)
    while d in days:
        streak += 1
        now2 = time.mktime(time.strptime(d, "%Y-%m-%d")) - 86400
        d = day(now2)
    wrong_open = [dict(w) for w in wrong if w["status"] == "open"]
    return {"today": today, "streak": streak, "by_type": by_type, "wrong_open": len(wrong_open), "ver": audio_version(),
            "items": {t: len([i for i in ITEMS[t] if i.get("status", "ready") == "ready"]) for t in ITEMS}}


def audio_version():
    """音频目录的版本号（最大 mtime + 文件数）。重新切过的音频文件名不变，前端用它给 URL 加 ?v= 以绕过学习机的一天缓存"""
    try:
        mt, n = 0, 0
        with os.scandir(os.path.join(CONTENT, "audio")) as it:
            for e in it:
                if e.is_file():
                    n += 1
                    mt = max(mt, int(e.stat().st_mtime))
        return "%x-%x" % (mt, n)
    except Exception:
        return ""


def wrongbook():
    with db() as con:
        rows = con.execute("SELECT * FROM wrong WHERE status='open' ORDER BY last_at DESC").fetchall()
    out = []
    for w in rows:
        it = BY_ID.get(w["type"], {}).get(w["item_id"], {})
        last = None
        with db() as con:
            a = con.execute("SELECT transcript,result FROM attempts WHERE type=? AND item_id=? ORDER BY id DESC LIMIT 1",
                            (w["type"], w["item_id"])).fetchone()
        if a:
            last = {"transcript": a["transcript"], "result": json.loads(a["result"])}
        out.append({"type": w["type"], "item_id": w["item_id"], "wrong_count": w["wrong_count"],
                    "right_count": w["right_count"],
                    "question": it.get("question") or ((it.get("table") or {}).get("title") if w["type"] == "gkrecord" else None)
                                or (it.get("text", "")[:60] + "…" if it.get("text") else ""),
                    "topic": it.get("topic") or "",
                    "options": it.get("options"), "answer": it.get("answer"), "ref_answers": it.get("ref_answers"),
                    "answers": it.get("answers"),
                    "audio": it.get("audio"), "last": last})
    return out


SECTION_NAMES = {"choice": "听后选择", "qa": "听后回答", "retell": "听后转述", "read": "短文朗读",
                 "gkrecord": "听后记录", "gkretell": "听后转述", "gkqa": "回答问题"}
DEFAULT_FULL = {"qa": 2, "retell": 10, "read": 9, "gkrecord": 6, "gkretell": 9, "gkqa": 2}
# 高考卷各节满分（北京卷：选择 15 题 21 分、记录 4 空 6 分、转述 9、朗读 8、回答 3 题 6 分 = 50；本机朗读按 9 分评分，成绩单折算成 8 分）
GK_SECTION_FULL = {"choice": 21, "gkrecord": 6, "gkretell": 9, "read": 8, "gkqa": 6}


def exam_summary(exam_id):
    """一场模拟考的成绩单：按题型汇总（中考：选择 9 / 回答 12 / 转述 10 / 朗读 9，满分 40；高考：满分 50），列出每题对错。"""
    with db() as con:
        rows = con.execute("SELECT * FROM attempts WHERE exam_id=? ORDER BY id", (exam_id,)).fetchall()
    secs = {}
    for r in rows:
        if r["type"] not in SECTION_NAMES:
            continue
        try:
            res = json.loads(r["result"])
        except Exception:
            res = {}
        s = secs.setdefault(r["type"], {"name": SECTION_NAMES[r["type"]], "score": 0, "full": 0, "items": []})
        it = BY_ID.get(r["type"], {}).get(r["item_id"], {})
        if r["type"] == "choice":
            s["full"] += 1.5
            good = bool(res.get("correct"))
            s["score"] += 1.5 if good else 0
            s["items"].append({"id": r["item_id"], "question": it.get("question", ""), "options": it.get("options"),
                               "answer": it.get("answer", ""), "mine": r["answer"], "correct": good,
                               "explain": it.get("explain", ""), "text": it.get("text", ""), "source": it.get("source", "")})
        elif r["type"] == "gkrecord":
            full = res.get("full", 6)
            s["full"] += full
            s["score"] += res.get("score", 0) or 0
            s["items"].append({"id": r["item_id"], "question": it.get("topic", ""), "mine": res.get("mine", []), "answers": it.get("answers", []),
                               "cells": res.get("cells", []), "correct": (res.get("score", 0) or 0) / full >= 0.72,
                               "score": res.get("score", 0), "full": full, "table": it.get("table"), "source": it.get("source", "")})
        else:
            full = res.get("full") or DEFAULT_FULL.get(r["type"], 0)
            s["full"] += full
            if res.get("unrecognized"):
                s["items"].append({"id": r["item_id"], "question": it.get("question", it.get("topic", "")), "mine": r["transcript"],
                                   "correct": False, "unrecognized": True, "ref": it.get("ref_answers") or it.get("sample", ""), "source": it.get("source", ""), "score": 0, "full": full})
            else:
                sc = res.get("score", 0) or 0
                s["score"] += sc
                s["items"].append({"id": r["item_id"], "question": it.get("question", it.get("topic", "")), "mine": r["transcript"],
                                   "correct": sc / res["full"] >= 0.72 if res.get("full") else False, "score": round(sc, 1), "full": res.get("full"),
                                   "ref": it.get("ref_answers") or it.get("sample", ""), "source": it.get("source", ""), "issues": res.get("issues") or [],
                                   "comment": res.get("comment", "")})
    for k in list(secs):
        if secs[k]["full"]:
            secs[k]["score"] = round(secs[k]["score"], 1)
        else:
            del secs[k]
    # 高考卷（exam_id 以 G 开头）各节满分按官方结构固定，中途退出也按 50 分制显示（顶部有"未完成"提示）；
    # 朗读本机按 9 分制评分，高考成绩单按官方 8 分折算
    gk = exam_id.startswith("G") or any(k.startswith("gk") for k in secs)
    if gk:
        for k in secs:
            if k in GK_SECTION_FULL:
                target = GK_SECTION_FULL[k]
                if secs[k]["full"] and target != secs[k]["full"]:
                    secs[k]["score"] = round(secs[k]["score"] * target / secs[k]["full"], 1)
                    for it in secs[k]["items"]:
                        if it.get("full"):
                            it["score"] = round((it.get("score") or 0) * target / it["full"], 1)
                            it["full"] = target
                secs[k]["full"] = target
    total = round(sum(s["score"] for s in secs.values()), 1)
    full = round(sum(s["full"] for s in secs.values()), 1)
    started = rows[0]["created_at"] if rows else None
    # 中考：转述和朗读是最后两步，都有记录才算考完；高考：回答问题是最后一步。中途退出的标"未完成"
    done = ("gkqa" in secs) if gk else (("retell" in secs) and ("read" in secs))
    return {"id": exam_id, "started": started, "done": done, "kind": "gaokao" if gk else "zhongkao", "sections": secs, "total": total, "full": full,
            "wrong": sum(1 for s in secs.values() for i in s["items"] if not i["correct"])}


# ---------------- HTTP ----------------
class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def log_request(self, code="-", size="-"):
        """请求记录到 content/_requests.log（排查学习机拿到的是不是新东西）"""
        try:
            with open(REQLOG, "a", encoding="utf-8") as f:
                f.write("%s %s %s\n" % (time.strftime("%m-%d %H:%M:%S"), code, self.requestline))
        except Exception:
            pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path, ctype):
        if not os.path.exists(path):
            self.send_response(404)
            self.end_headers()
            return
        size = os.path.getsize(path)
        audio = ctype.startswith("audio/")
        etag = '"%x-%x"' % (int(os.path.getmtime(path)), size)
        cc = "public, max-age=0, must-revalidate" if audio else "no-cache, no-store, must-revalidate"
        if audio and self.headers.get("If-None-Match") == etag:  # 学习机带着 ETag 来问：文件没变就 304，变了重下
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", cc)
            self.end_headers()
            return
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and rng.startswith("bytes="):
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m.group(1):
                start = int(m.group(1))
            if m.group(2):
                end = min(int(m.group(2)), end)
            self.send_response(206)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if audio:
            self.send_header("ETag", etag)
        # 页面/脚本/样式不许缓存（改版后学习机立刻生效）；音频每次用 ETag 核对（304 很便宜），重新切过的录音当天就生效
        self.send_header("Cache-Control", cc)
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p, q = u.path, urllib.parse.parse_qs(u.query)
        try:
            if p in ("/", "/index.html"):
                return self._file(os.path.join(HERE, "index.html"), "text/html; charset=utf-8")
            if p == "/app.js":
                return self._file(os.path.join(HERE, "app.js"), "application/javascript; charset=utf-8")
            if p == "/style.css":
                return self._file(os.path.join(HERE, "style.css"), "text/css; charset=utf-8")
            if p.startswith("/audio/"):
                name = os.path.basename(p)
                return self._file(os.path.join(CONTENT, "audio", name), "audio/mpeg")
            if p == "/api/home":
                load_content()
                return self._json(stats())
            if p == "/api/items":
                load_content()
                t = q.get("type", ["qa"])[0]
                cnt = int(q.get("count", ["5"])[0])
                topic = q.get("topic", [None])[0]
                ex = q.get("exclude", [""])[0].split(",")
                return self._json(pick_items(t, cnt, topic, ex, bygroup=q.get("bygroup", ["0"])[0], read_id=q.get("read_id", [None])[0], prefer=q.get("prefer", [None])[0]))
            if p == "/api/item":
                return self._json(BY_ID.get(q.get("type", [""])[0], {}).get(q.get("id", [""])[0], {"error": "not found"}))
            if p == "/api/papers":
                return self._json(PAPERS)
            if p == "/api/wrongbook":
                return self._json(wrongbook())
            if p == "/api/exam":
                return self._json(exam_summary(q.get("id", [""])[0]))
            if p == "/api/exams":
                with db() as con:
                    ids = [r[0] for r in con.execute("SELECT DISTINCT exam_id FROM attempts WHERE exam_id IS NOT NULL AND exam_id!='' ORDER BY id DESC").fetchall()]
                return self._json([exam_summary(i) for i in ids[-30:]])
            if p == "/api/topics":
                t = q.get("type", ["qa"])[0]
                return self._json(sorted(set(i.get("topic") for i in ITEMS.get(t, []) if i.get("topic"))))
            return self._json({"error": "not found"}, 404)
        except Exception as e:
            return self._json({"error": str(e)[:200]}, 500)

    def do_POST(self):
        p = self.path
        n = int(self.headers.get("Content-Length", 0))
        try:
            if p == "/api/transcribe":
                return self._json(transcribe(self.rfile.read(n)))
            data = json.loads(self.rfile.read(n) or b"{}")
            if p == "/api/grade":
                res, item = grade(data)
                if "error" not in res:
                    record(data, res, item)
                return self._json(res)
            if p == "/api/wrongbook/master":
                with db() as con:
                    con.execute("UPDATE wrong SET status='mastered' WHERE type=? AND item_id=?", (data["type"], data["item_id"]))
                return self._json({"ok": 1})
            return self._json({"error": "not found"}, 404)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return self._json({"error": str(e)[:200]}, 500)


def main():
    init_db()
    print("v2 trainer on http://127.0.0.1:%d  items: %s  papers: %d" % (PORT, {t: len(v) for t, v in ITEMS.items()}, len(PAPERS)), flush=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    srv.serve_forever()


if __name__ == "__main__":
    main()
