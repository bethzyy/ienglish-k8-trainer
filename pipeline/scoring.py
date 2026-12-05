"""v2 评分模块：朗读对齐 / 听后回答 / 听后转述 / 听后选择。
所有分数都是练习估算（口径见 research/05 §3），不是官方评分。
本模块只做"本地可算"的部分；需要语义判断的（回答的结构/时态、转述的要点命中）由 server 调 GLM，
失败时用这里的兜底规则。
"""
import re
from difflib import SequenceMatcher

# ---------------- 文本归一 ----------------
_EQUIV = [
    (r"\btwo times\b", "twice"), (r"\bone time\b", "once"), (r"\bthree times\b", "three times"),
    (r"\b(\d+) times\b", r"\1 times"),
    (r"\btill\b", "until"), (r"\bok\b", "okay"), (r"\byeah\b", "yes"),
    (r"\bcause\b", "because"), (r"\bcoz\b", "because"), (r"\bcos\b", "because"),
    (r"\bgonna\b", "going to"), (r"\bwanna\b", "want to"), (r"\bgotta\b", "got to"),
    (r"\bmr\.\b", "mister"), (r"\bmrs\.\b", "missus"), (r"\bdr\.\b", "doctor"),
    (r"\bcan't\b", "cannot"), (r"\bcannot\b", "can not"), (r"\bwon't\b", "will not"),
    (r"\bdon't\b", "do not"), (r"\bdoesn't\b", "does not"), (r"\bdidn't\b", "did not"),
    (r"\bisn't\b", "is not"), (r"\baren't\b", "are not"), (r"\bwasn't\b", "was not"),
    (r"\bweren't\b", "were not"), (r"\bhasn't\b", "has not"), (r"\bhaven't\b", "have not"),
    (r"\bi'm\b", "i am"), (r"\bit's\b", "it is"), (r"\bthat's\b", "that is"), (r"\bthere's\b", "there is"),
    (r"\bwhat's\b", "what is"), (r"\blet's\b", "let us"), (r"\bi'll\b", "i will"), (r"\bwe'll\b", "we will"),
    (r"\bhe's\b", "he is"), (r"\bshe's\b", "she is"), (r"\byou're\b", "you are"), (r"\bthey're\b", "they are"),
    (r"\bi've\b", "i have"), (r"\bwe've\b", "we have"), (r"\bthey've\b", "they have"),
    (r"\bwouldn't\b", "would not"), (r"\bcouldn't\b", "could not"), (r"\bshouldn't\b", "should not"),
]
# 识别易混的近音词：映射到标准词（两边都映射，所以方向无所谓）
_HOMO = {
    "add": "at", "awe": "of", "ov": "of", "den": "then", "z": "the",
    "wear": "where", "hear": "here", "write": "right", "no": "know", "sea": "see", "bee": "be",
    "won": "one", "son": "sun", "meat": "meet", "week": "weak", "weather": "whether",
    "hour": "our", "flour": "flower", "peace": "piece", "break": "brake",
}
_HOMOPHONES = [
    {"to", "too", "two"}, {"their", "there"}, {"its", "it"}, {"by", "buy", "bye"}, {"for", "four"},
]
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()  # 20..90


def _num2words(n):
    n = int(n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _num2words(n % 100))
    return " ".join(_ONES[int(c)] for c in str(n))


def _num2words_str(m):
    return _num2words(m.group(0))


def norm_tokens(s):
    """文本 -> 小写词元列表（数字转英文、缩写展开、近音词归一）。"""
    s = " " + (s or "").lower() + " "
    s = re.sub(r"(\d)[.:](\d)", r"\1 \2", s)
    s = re.sub(r"(?<!\d)(\d+)(?!\d)", _num2words_str, s)
    for pat, rep in _EQUIV:
        s = re.sub(pat, rep, s)
    toks = re.findall(r"[a-z']+", s)
    return [_HOMO.get(w, w) for w in toks]


_F_PLURALS = ("wolf", "knife", "leaf", "loaf", "half", "calf", "self", "shelf", "thief", "wife", "elf", "scarf", "dwarf", "hoof", "sheaf")


def _stem(w):
    """极简词干：复数/三单/过去式/进行时。
    -ves → -f 只对真正的 f 结尾名词（wolves/knives/shelves…），loves/gives/improves 这类动词只去 s；
    -es 只在 s/x/z/ch/sh 结尾时去掉（watches/boxes），love+s 这类只去 s（否则 loves→lov 对不上 love）。
    所有格 's / s' 先去掉（boy's → boy，teachers' → teacher）。"""
    if w.endswith("'s") and len(w) >= 3:
        w = w[:-2]
    w = w.rstrip("'")
    if not w:
        return ""
    if w.endswith("ves") and len(w) >= 5 and (w[:-3] + "f") in _F_PLURALS:
        return w[:-3] + "f"
    if w.endswith("ies") and len(w) >= 4:
        return w[:-3] + "y"
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            if suf == "es" and not w[:-2].endswith(("s", "x", "z", "ch", "sh")):
                continue
            if suf == "s" and w.endswith("ss"):  # class/glass 本身以 ss 结尾，不是复数
                continue
            return w[: len(w) - len(suf)]
    return w


def words_equal(a, b):
    """两个归一后的词是否算同一个（词形变化 + 同音容错）。"""
    if a == b:
        return True
    if _stem(a) == _stem(b):
        return True
    for g in _HOMOPHONES:
        if a in g and b in g:
            return True
    return False


# ---------------- 朗读 ----------------
def _interp(x, pts):
    """分段线性插值：pts = [(x0,y0),(x1,y1)...] 按 x 降序给出。"""
    if x >= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x1 <= x < x0:
            return y1 + (y0 - y1) * (x - x1) / (x0 - x1) if x0 != x1 else y0
    return pts[-1][1]


def align_reading(original, transcript, word_times=None, duration=None):
    """原文 vs 识别文本的词级对齐。返回指标 dict（见 return）。"""
    ref, hyp = norm_tokens(original), norm_tokens(transcript or "")
    n = len(ref)
    if n == 0:
        return {"error": "empty reference"}
    # 带容错的对齐：先用 difflib 找大致块，再在 replace 块里做词级容错配对
    sm = SequenceMatcher(None, ref, hyp, autojunk=False)
    matched, deleted, inserted, substituted = 0, [], [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            matched += i2 - i1
        elif tag == "delete":
            deleted.extend(range(i1, i2))
        elif tag == "insert":
            inserted.extend(hyp[j1:j2])
        else:  # replace：容错配对；配不上的原文词算“读错”，多出来的识别词算“加读”
            r_idx = list(range(i1, i2))
            h_idx = list(range(j1, j2))
            used = set()
            for ri in r_idx:
                hit = None
                for hj in h_idx:
                    if hj in used:
                        continue
                    if words_equal(ref[ri], hyp[hj]):
                        hit = hj
                        break
                if hit is None:
                    substituted.append(ri)
                else:
                    used.add(hit)
                    matched += 1
            inserted.extend(hyp[hj] for hj in h_idx if hj not in used)
    missed = sorted(deleted + substituted)          # 漏读 + 读错
    coverage = matched / n                           # 完整性 C = M / N（准确性 A 在下面算）
    # 词尾规则命中：原文中 -s/-es/-ed 词，被正确读出的比例
    suffix_ids = [i for i, w in enumerate(ref) if re.search(r"(es|ed|s)$", w) and len(w) >= 4]
    suffix_hit = sum(1 for i in suffix_ids if i not in missed) / max(1, len(suffix_ids))
    # 语速：按发声时间（有词级时间戳用时间戳，否则用录音时长）
    speech_sec = None
    pauses1, pauses3 = 0, 0
    if word_times and len(word_times) >= 2:
        try:
            t0, t1 = word_times[0]["s"], word_times[-1]["e"]
            speech_sec = max(0.1, t1 - t0)
            for a, b in zip(word_times, word_times[1:]):
                gap = b["s"] - a["e"]
                if gap >= 3.0:
                    pauses3 += 1
                elif gap >= 1.0 and not re.search(r"[,.!?;:]$", a.get("w", "").strip()):
                    pauses1 += 1
        except (KeyError, TypeError):
            pass
    if speech_sec is None:
        speech_sec = max(0.1, (duration or 0) - 0.0)
    wpm = len(hyp) / speech_sec * 60
    # 重复/回读：识别文本里紧邻重复的 2-gram（如 "i like i like"）
    repeats = 0
    for k in range(len(hyp) - 3):
        if hyp[k] == hyp[k + 2] and hyp[k + 1] == hyp[k + 3]:
            repeats += 1
    # 加读里的虚词（a/the/and…）不算错：口误填充很常见
    inserted = [w for w in inserted if w not in _STOP]
    accuracy = max(0.0, 1 - (len(substituted) + len(inserted)) / n)
    # 估算分（9 分）：完整性 1.8 + 语言运用 7.2（口径见 research/05 §3.2）
    c_score = _interp(coverage, [(0.95, 1.8), (0.85, 1.5), (0.70, 1.1), (0.50, 0.6), (0.0, 0.0)])
    acc = 1 - len(missed) / n  # “读对率”：漏读也算没读对，用于分档
    if acc >= 0.90 and accuracy >= 0.90 and pauses3 == 0 and suffix_hit >= 0.9:
        lang, floor = 7.2, 6.0
    elif acc >= 0.80 and accuracy >= 0.80 and pauses3 <= 1:
        lang, floor = 6.0, 4.3
    elif acc >= 0.65:
        lang, floor = 4.3, 2.5
    else:
        lang, floor = (1.0 + 1.5 * max(0.0, acc) / 0.65) * min(1.0, acc / 0.2), 0.0  # 几乎没读对 → 趋近 0
    lang = max(floor, lang - 0.1 * min(pauses1, 5) - 0.2 * repeats)
    score = round(c_score + lang, 1)
    tips = []
    if coverage < 0.95:
        tips.append("有漏读：先把文章读全，再追求速度。")
    if suffix_ids and suffix_hit < 0.9:
        tips.append("注意词尾 -s / -ed，别吞掉。")
    if wpm and wpm < 60:
        tips.append("语速偏慢（%d 词/分），考试 2 分钟可能读不完。" % wpm)
    if wpm > 160:
        tips.append("语速偏快（%d 词/分），小心吞音。" % wpm)
    if pauses3:
        tips.append("有 %d 处停顿超过 3 秒，长停顿会影响流畅度评分。" % pauses3)
    if repeats:
        tips.append("有 %d 处回读/重复，读错了直接往下读，不要回头。" % repeats)
    if not tips:
        tips.append("读得完整又流畅，保持！")
    return {
        "n": n, "matched": matched, "coverage": round(coverage, 3), "accuracy": round(accuracy, 3),
        "missed": [ref[i] for i in missed], "deleted": [ref[i] for i in deleted],
        "substituted": [ref[i] for i in substituted], "inserted": inserted,
        "suffix_hit": round(suffix_hit, 2), "wpm": round(wpm), "speech_sec": round(speech_sec, 1),
        "pauses1": pauses1, "pauses3": pauses3, "repeats": repeats,
        "score": score, "full": 9, "band": band(score, 9), "tips": tips,
    }


def band(score, full):
    r = score / full if full else 0
    return "优秀" if r >= 0.9 else "良好" if r >= 0.72 else "合格" if r >= 0.5 else "待加强"


# ---------------- 听后回答（本地兜底） ----------------
_NEG = {"not", "no", "never", "nothing", "nobody", "none", "neither", "nor", "without"}


def _is_neg(w):
    return w in _NEG or "n't" in w or w.endswith("nt") and w[:-2] + "n't" in ("don't", "doesn't", "didn't", "isn't", "aren't", "wasn't", "weren't", "can't", "couldn't", "won't", "wouldn't", "hasn't", "haven't", "hadn't")


_CLAUSE_SPLIT = re.compile(r"[.,;:!?]+|\b(?:but|because|so|although|though|however|then)\b", re.I)


def _neg_flags(text):
    """按子句（标点 / but / because / so ... 切开）给每个词元打“是否被否定”标记，返回 (词元列表, 标记列表)：
    同一子句里、前面 ≤2 个实词内出现过 not / n't / no / never 的词算被否定。
    'It is not warm and sunny' → warm、sunny 都被否定；'she doesn't want to make her co-workers sick' → sick 隔了 3 个实词，不算。"""
    toks, flags = [], []
    for clause in _CLAUSE_SPLIT.split(text or ""):
        ct = norm_tokens(clause)
        toks.extend(ct)
        last_neg = -99  # 最近一个否定词的实词序号
        cidx = 0
        for k, t in enumerate(ct):
            # norm_tokens 把 no 归一成了 know（近音词表），"have/has/had know" 其实是 "no"
            if _is_neg(t) or (t == "know" and k > 0 and ct[k - 1] in ("have", "has", "had")):
                last_neg = cidx
                flags.append(True)
                continue
            flags.append(0 <= cidx - last_neg <= 2)
            if t not in _STOP:
                cidx += 1
    return toks, flags


def keyword_hits(keywords, transcript):
    """keywords: [[k1, syn1, syn2], [k2], ...] 每组任一词命中即算该组命中。
    否定守卫：关键词被否定（It is NOT warm and sunny）不算命中，除非这组关键词自己就带否定（doesn't like / No）。
    返回 (hit_count, total, hit_groups, missing_groups)。"""
    toks, neg = _neg_flags(transcript)
    if not transcript:
        toks = []
    hit, total, hits, missing = 0, 0, [], []
    for grp in keywords:
        total += 1
        alts = norm_tokens(" ".join(grp))
        grp_has_neg = any(_is_neg(a) for a in alts)
        ok = False
        for i, t in enumerate(toks):
            if any(words_equal(t, a) or _stem(t) == _stem(a) for a in alts):
                if grp_has_neg or not neg[i]:
                    ok = True
                    break
        if ok:
            hit += 1
            hits.append(grp[0])
        else:
            missing.append(grp[0])
    return hit, total, hits, missing


def score_qa_local(keywords, transcript):
    hit, total, hits, missing = keyword_hits(keywords, transcript)
    k = hit / total if total else 0
    score = 2 if (total and k >= 1.0) else 1 if k > 0 else 0
    return {"k": round(k, 2), "hits": hits, "missing": missing, "score": score, "full": 2,
            "band": band(score, 2) if transcript else "未识别"}


def _norm_group(grp):
    return norm_tokens(" ".join(grp))


# ---------------- 听后转述（本地兜底） ----------------
def _point_hit(p, toks):
    """一个要点算不算命中：要点文本的内容词命中 60% 以上，或任一 alts 同义关键词组的内容词命中 60% 以上。"""
    groups = []
    content = [a for a in norm_tokens(p["text"]) if a not in _STOP]
    if content:
        groups.append(content)
    for alt in p.get("alts", []) or []:
        g = [a for a in norm_tokens(alt) if a not in _STOP]
        if g:
            groups.append(g)
    for g in groups:
        if sum(1 for c in g if any(words_equal(c, t) for t in toks)) / len(g) >= 0.6:
            return True
    return False


def score_retell_local(points, opening, transcript):
    """points: [{"id","text","alts":[...]}]"""
    toks = norm_tokens(transcript or "")
    hit_ids = [p["id"] for p in points if _point_hit(p, toks)]
    opening_hit = False
    if opening:
        oc = [a for a in norm_tokens(opening) if a not in _STOP][:4]
        opening_hit = bool(oc) and sum(1 for c in oc if any(words_equal(c, t) for t in toks)) >= max(1, len(oc) - 1)
    h = len(hit_ids) / len(points) if points else 0
    content_score = 1.0 * (1 if opening_hit else 0) + 3.5 * h
    return {"opening_hit": opening_hit, "hit_ids": hit_ids, "h": round(h, 2),
            "content_score": round(content_score, 1), "note": "local-fallback"}


_STOP = {"a", "an", "the", "in", "at", "on", "to", "of", "for", "and", "or", "but", "is", "are",
         "was", "were", "be", "been", "it", "its", "this", "that", "there", "he", "she", "they", "we", "i",
         "his", "her", "their", "my", "will", "would", "can", "could", "have", "has", "had", "do", "does", "did",
         "with", "from", "by", "as", "s", "not", "no"}
