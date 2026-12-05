# -*- coding: utf-8 -*-
"""VOA Let's Learn English：字幕行 ↔ whisper 词级时间戳对齐 → 切出 40–60 词的对话片段（真人原声）。
用法：python segment_voa.py [--level L1|L2] [--min 35] [--max 65] [--dry]
输出：content/audio/voa_<level>_<课号>_<序号>.mp3 + content/assets_voa.json
"""
import os, re, sys, json, glob, subprocess, sys as _sys
_sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import scoring as S

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
SRC = os.path.join(ROOT, "research", "audio", "VOA-LetsLearnEnglish")
TRS = os.path.join(ROOT, "content", "transcripts")
AUD = os.path.join(ROOT, "content", "audio")
OUT = os.path.join(ROOT, "content", "assets_voa.json")
FF = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer\ffmpeg.exe"
if not os.path.exists(FF):
    FF = "ffmpeg"


def parse_captions(path):
    """返回 [{"speaker","text","scene"}]；跳过页眉页尾。"""
    lines = []
    started = False
    for raw in open(path, encoding="utf-8").read().splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if not started:
            if re.match(r"^[A-Z][A-Za-z .']{2,30}:\s", s) and "Let's Learn English" not in s and "Lesson" not in s:
                started = True
            else:
                continue
        if s in ("XS", "SM", "MD", "LG") or s.startswith("See how well you understand") \
                or s.startswith("Print Options") or s.startswith("Link has been"):
            if s.startswith("XS") or s.startswith("SM"):
                break
            continue
        m = re.match(r"^([A-Z][A-Za-z .']*?):\s*(.*)$", s)
        if m and len(m.group(1)) <= 22:
            lines.append({"speaker": m.group(1).strip(), "text": m.group(2).strip()})
        elif s.startswith("(") and s.endswith(")"):
            lines.append({"speaker": None, "text": s, "scene": True})
        else:
            lines.append({"speaker": None, "text": s, "scene": False})
    return lines


def load_words(level, base):
    p = os.path.join(TRS, "VOA_" + level, base + ".json")
    if not os.path.exists(p):
        return None
    d = json.load(open(p, encoding="utf-8"))
    words = []
    for seg in d["segments"]:
        for w in seg["words"]:
            words.append({"w": w["w"], "s": w["s"], "e": w["e"]})
    return words


def align(lines, words):
    """单调对齐：给每个 whisper 词打上字幕行号（-1 = 字幕里没有）。"""
    cap = []  # (line_idx, token)
    for li, ln in enumerate(lines):
        for t in S.norm_tokens(ln["text"]):
            cap.append((li, t))
    # 逐词归一，保证与 words 一一对应（norm_tokens 会展开缩写，所以不能整句转）
    hyp = []
    for x in words:
        t = S.norm_tokens(x["w"].replace("'", ""))
        hyp.append(t[0] if t else "")
    from difflib import SequenceMatcher
    sm = SequenceMatcher(None, [c[1] for c in cap], hyp, autojunk=False)
    assign = [-1] * len(words)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                assign[j1 + k] = cap[i1 + k][0]
        elif tag == "replace":
            # 块内做容错配对
            used = set()
            for ci in range(i1, i2):
                for hj in range(j1, j2):
                    if hj in used:
                        continue
                    if hyp[hj] and S.words_equal(cap[ci][1], hyp[hj]):
                        assign[hj] = cap[ci][0]
                        used.add(hj)
                        break
    return assign


def build_turns(lines, words, assign):
    """把词按说话人分组：连续同一行号、间隔 <1.0s 的词为一轮；字幕没有的词沿用上一轮说话人。"""
    turns = []
    cur = None
    for i, w in enumerate(words):
        li = assign[i]
        if li < 0:
            label = cur["line"] if cur else -1
        else:
            label = li
        gap = (w["s"] - words[i - 1]["e"]) if i else 0
        if cur is None or label != cur["line"] or gap > 1.0:
            if cur:
                turns.append(cur)
            cur = {"line": label, "start": w["s"], "end": w["e"], "words": [w["w"]],
                   "speaker": lines[label]["speaker"] if label >= 0 else None,
                   "scene": lines[label].get("scene") if label >= 0 else False,
                   "covered": 0, "total": 0}
        else:
            cur["end"] = w["e"]
            cur["words"].append(w["w"])
        cur["total"] += 1
        if li >= 0:
            cur["covered"] += 1
    if cur:
        turns.append(cur)
    for t in turns:
        t["text"] = re.sub(r"\s+", " ", "".join(t["words"])).strip()
        t["n"] = len(S.norm_tokens(t["text"]))
    return turns


def pick_segments(turns, nmin, nmax):
    """贪心：从每一轮开始，攒到 ≥nmin 词后在说话人切换处收口；段内不能有场景标记/旁白。"""
    segs, i = [], 0
    while i < len(turns):
        if turns[i]["speaker"] is None or turns[i]["scene"]:
            i += 1
            continue
        j, n = i, 0
        ok = True
        while j < len(turns) and n < nmin:
            if turns[j]["speaker"] is None or turns[j]["scene"] or turns[j]["speaker"] == "Professor Bot":
                ok = n >= nmin
                break
            n += turns[j]["n"]
            j += 1
        # 继续到合适收口（不超过 nmax）
        while j < len(turns) and n + turns[j]["n"] <= nmax and turns[j]["speaker"] not in (None, "Professor Bot") and not turns[j]["scene"]:
            n += turns[j]["n"]
            j += 1
        if ok and nmin <= n <= nmax:
            chunk = turns[i:j]
            speakers = sorted(set(t["speaker"] for t in chunk))
            if len(speakers) >= 2:
                cov = sum(t["covered"] for t in chunk) / max(1, sum(t["total"] for t in chunk))
                segs.append({"start": chunk[0]["start"], "end": chunk[-1]["end"], "n": n,
                             "speakers": speakers, "coverage": round(cov, 2),
                             "text": " ".join(t["text"] for t in chunk)})
            i = j
        else:
            i += 1
    return segs


def cut(src, dst, start, end):
    ss = max(0, start - 0.3)
    to = end + 0.4
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", src, "-ss", "%.2f" % ss, "-to", "%.2f" % to,
                    "-ac", "1", "-ar", "22050", "-b:a", "48k", dst], check=True)


def main():
    args = sys.argv[1:]
    levels = [args[args.index("--level") + 1]] if "--level" in args else ["L1", "L2"]
    nmin = int(args[args.index("--min") + 1]) if "--min" in args else 35
    nmax = int(args[args.index("--max") + 1]) if "--max" in args else 65
    dry = "--dry" in args
    os.makedirs(AUD, exist_ok=True)
    assets = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else []
    have = set(a["id"] for a in assets)
    for level in levels:
        for txt in sorted(glob.glob(os.path.join(SRC, level, "*.txt"))):
            base = os.path.splitext(os.path.basename(txt))[0]
            m = re.match(r"(\d+)_Lesson (\d+)_(.*)$", base)
            lesson_no, title = m.group(2), m.group(3).strip("_ !")
            words = load_words(level, base)
            if not words:
                print("no transcript for", base)
                continue
            lines = parse_captions(txt)
            assign = align(lines, words)
            turns = build_turns(lines, words, assign)
            segs = pick_segments(turns, nmin, nmax)
            mp3 = os.path.join(SRC, level, base + ".mp3")
            print("%s L%s #%s %s: %d turns -> %d segments" % (level, level, lesson_no, title, len(turns), len(segs)))
            for k, sg in enumerate(segs, 1):
                aid = "voa_%s_%02d_%d" % (level.lower(), int(lesson_no), k)
                if aid in have:
                    continue
                dst = os.path.join(AUD, aid + ".mp3")
                if not dry:
                    cut(mp3, dst, sg["start"], sg["end"])
                assets.append({"id": aid, "kind": "dialogue", "source": "VOA Let's Learn English %s Lesson %s: %s" % (level, lesson_no, title),
                               "license": "VOA public domain (learningenglish.voanews.com)", "level": level, "topic": title,
                               "file": "audio/" + aid + ".mp3", "text": sg["text"], "speakers": sg["speakers"],
                               "words": sg["n"], "caption_coverage": sg["coverage"], "duration": round(sg["end"] - sg["start"], 1),
                               "status": "new"})
                print("   %s  %.1fs %dw cov=%.2f [%s] %s" % (aid, sg["end"] - sg["start"], sg["n"], sg["coverage"], "/".join(sg["speakers"]), sg["text"][:90]))
    if not dry:
        json.dump(assets, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("total assets:", len(assets))


if __name__ == "__main__":
    main()
