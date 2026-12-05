# -*- coding: utf-8 -*-
"""整体自检：每段被 ready 题目引用的音频，重新用 whisper 听一遍，和题目的原文 text 比对。
抓的是：切错段（音频和文字不是一段）、文件被覆盖/错位、空文件、题目的答案在录音里听不到。
用法：python audit_audio_text.py [--model base.en] [--prefix zt_,bj] [--limit N] [--workers 1]
输出：content/_audit_audio.json + 控制台里所有可疑项
"""
import os, re, sys, json, difflib, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import fastwhisper

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = os.path.join(ROOT, "content", "items.json")
AUD = os.path.join(ROOT, "content", "audio")
OUT = os.path.join(ROOT, "content", "_audit_audio.json")


def toks(s):
    return re.findall(r"[a-z0-9']+", (s or "").lower())


def norm_tok(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())


def main():
    args = sys.argv[1:]
    model_name = args[args.index("--model") + 1] if "--model" in args else "base.en"
    prefixes = args[args.index("--prefix") + 1].split(",") if "--prefix" in args else None
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else 0
    model = fastwhisper.load_model(model_name)
    items = json.load(open(ITEMS, encoding="utf-8"))
    ready = [it for it in items if it.get("status", "ready") == "ready" and it.get("audio")]
    by_audio = {}
    for it in ready:
        by_audio.setdefault(it["audio"], []).append(it)
    names = sorted(by_audio)
    if prefixes:
        names = [n for n in names if any(n.startswith(p) for p in prefixes)]
    if limit:
        names = names[:limit]
    if "--rerun" in args:  # 第二遍：只复核上一遍可疑的，用更准的模型
        prev = json.load(open(OUT, encoding="utf-8"))
        flagged = set(r["audio"] for r in prev if r.get("why") or r.get("error"))
        keep = [r for r in prev if r["audio"] not in flagged]
        names = [n for n in names if n in flagged]
        print("rerun %d flagged files with %s" % (len(names), model_name))
    else:
        keep = []
    print("auditing %d audio files (of %d ready items)" % (len(names), len(ready)), flush=True)
    report, bad = [], []
    t0 = time.time()
    for i, name in enumerate(names, 1):
        its = by_audio[name]
        path = os.path.join(AUD, name)
        r = {"audio": name, "n_items": len(its), "source": its[0].get("source", "")}
        if not os.path.exists(path):
            r["error"] = "missing file"
            bad.append(r)
            report.append(r)
            continue
        text = its[0].get("text") or ""
        try:
            segs, info = model.transcribe(path, language="en", beam_size=1, vad_filter=False, temperature=0,
                                          condition_on_previous_text=False)
            heard = " ".join(s.text.strip() for s in segs)
        except Exception as e:
            r["error"] = "transcribe failed: %s" % e
            bad.append(r)
            report.append(r)
            continue
        a, b = toks(text), toks(heard)
        ratio = difflib.SequenceMatcher(None, a, b).ratio()
        # 录音常把材料读两遍（真题本来就是两遍），heard 往往是 text 的超集 → 看 text 有多少被听到（覆盖率）
        matched = sum(bl.size for bl in difflib.SequenceMatcher(None, a, b).get_matching_blocks())
        cover = matched / max(1, len(a))
        r["ratio"] = round(ratio, 2)
        r["cover"] = round(cover, 2)
        r["duration"] = round(info.duration, 1)
        r["heard"] = heard[:300]
        r["text"] = text[:300]
        # 题目的答案/关键词能不能在录音里听到
        misses = []
        for it in its:
            ans = it.get("answer")
            if it.get("type") == "choice" and isinstance(ans, str) and ans[:1] in "ABCD":
                opts = it.get("options") or []
                k = "ABCD".index(ans[:1])
                if k < len(opts):
                    words = [w for w in toks(opts[k]) if len(w) > 2 and w not in ("the", "and", "was", "were", "has", "have", "had", "his", "her", "their", "this", "that", "with", "for", "from")]
                    hb = set(norm_tok(w) for w in b)
                    hit = sum(1 for w in words if norm_tok(w) in hb or (w.endswith("s") and norm_tok(w[:-1]) in hb))
                    if words and hit / len(words) < 0.5:
                        misses.append({"item": it["id"], "answer": opts[k], "hit": "%d/%d" % (hit, len(words))})
            elif it.get("type") == "qa":
                kws = it.get("keywords") or []
                hb = set(norm_tok(w) for w in b)
                for g in kws:
                    ok_group = False
                    for kw in g:
                        kt = [norm_tok(w) for w in toks(kw) if w]
                        if kt and all((k in hb) or (k.endswith("s") and k[:-1] in hb) for k in kt):
                            ok_group = True
                            break
                    if not ok_group:
                        misses.append({"item": it["id"], "keyword_group": g})
        r["answer_misses"] = misses
        if cover < 0.7 or misses or info.duration < 2.0:
            r["why"] = ("low cover %.2f" % cover if cover < 0.7 else "") + (" misses" if misses else "") + (" short" if info.duration < 2.0 else "")
            bad.append(r)
        report.append(r)
        if i % 20 == 0:
            print("  %d/%d done, %d suspicious, %.0fs" % (i, len(names), len(bad), time.time() - t0), flush=True)
    report = keep + report
    json.dump(report, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("DONE %d files, %d suspicious, %.0fs -> %s" % (len(report), len(bad), time.time() - t0, OUT))
    for r in bad:
        print("!!", r["audio"], r.get("why") or r.get("error"), "| cover", r.get("cover"), "|", r.get("source", "")[:30])
        if r.get("answer_misses"):
            print("    misses:", json.dumps(r["answer_misses"], ensure_ascii=False)[:300])
        if r.get("cover") is not None and r["cover"] < 0.7:
            print("    text :", r["text"][:160])
            print("    heard:", r["heard"][:160])


if __name__ == "__main__":
    main()
