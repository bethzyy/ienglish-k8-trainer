# -*- coding: utf-8 -*-
"""题库结构校验（不调用模型）：字段、选项、答案、音频文件、重复题、关键词是否在原文里。
用法：python validate_items.py   → 打印问题清单，并写 content/_validate_struct.json"""
import os, re, json, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = os.path.join(ROOT, "content", "items.json")
AUD = os.path.join(ROOT, "content", "audio")
OUT = os.path.join(ROOT, "content", "_validate_struct.json")
STOP = set("a an the in at on to of for and or but is are was were be been it its this that there he she they we i his her their my "
           "will would can could have has had do does did with from by as s not no yes oh ok okay well so just".split())


def toks(s):
    return re.findall(r"[a-z']+", (s or "").lower())


def stem(w):
    for suf in ("'s", "ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def in_text(phrase, text_toks):
    pt = [stem(w) for w in toks(phrase) if w]
    if not pt:
        return True
    tt = set(stem(w) for w in text_toks)
    return all(p in tt for p in pt)


def check(it, reads):
    p = []
    t = it["type"]
    iid = it["id"]
    for k in ("id", "type", "source", "status"):
        if not it.get(k):
            p.append("missing " + k)
    if not (it.get("text") or "").strip():
        p.append("empty text")
    if it.get("audio"):
        f = os.path.join(AUD, it["audio"])
        if not os.path.exists(f):
            p.append("audio missing: " + it["audio"])
        elif os.path.getsize(f) < 2000:
            p.append("audio too small: " + it["audio"])
    if t == "choice":
        opts = it.get("options") or []
        if len(opts) != 3:
            p.append("options != 3")
        else:
            low = [o.strip().lower() for o in opts]
            if len(set(low)) != 3:
                p.append("duplicate options")
            for o in opts:
                if not o.strip():
                    p.append("empty option")
                if re.match(r"^[A-Da-d][.)]\s", o):
                    p.append("option has letter prefix: " + o[:20])
                if re.search(r"\b[Hh]e/[Ss]he\b", o):
                    p.append("He/She in option")
                if len(toks(o)) > 30:
                    p.append("option too long")
            a = it.get("answer", "")
            if a not in ("A", "B", "C"):
                p.append("bad answer letter %r" % a)
            elif not opts["ABC".index(a)].strip():
                p.append("answer option empty")
            if len(toks(opts["ABC".index(it.get("answer", "A"))])) > 2.0 * max(1, sum(len(toks(o)) for o in opts) / 3.0):
                p.append("correct option much longer than others (test clue)")
        q = it.get("question", "")
        if "?" not in q:
            p.append("question without ?")
        if not it.get("explain"):
            p.append("no explain")
    elif t == "qa":
        q = it.get("question", "")
        if "?" not in q:
            p.append("question without ?")
        if not it.get("ref_answers"):
            p.append("no ref_answers")
        kws = it.get("keywords") or []
        if not kws:
            p.append("no keywords")
        tt = toks(it.get("text", ""))
        has_content = [bool([w for x in g for w in toks(x) if w not in STOP] or [c for x in g for c in x if c.isdigit()]) for g in kws]
        for i, g in enumerate(kws):
            if not g or not any((x or "").strip() for x in g):
                p.append("empty keyword group")
                continue
            if not any(in_text(x, tt) for x in g if x):
                p.append("keyword group not in text: %s" % json.dumps(g, ensure_ascii=False))
            if not has_content[i] and any(has_content):
                p.append("stopword-only group next to content groups: %s" % json.dumps(g, ensure_ascii=False))
        if len(kws) > 3:
            p.append("more than 3 keyword groups")
    elif t == "retell":
        pts = it.get("points") or []
        if not (4 <= len(pts) <= 6):
            p.append("points count %d" % len(pts))
        for pt in pts:
            if not pt.get("text") or not pt.get("alts"):
                p.append("point missing text/alts: %s" % json.dumps(pt, ensure_ascii=False)[:60])
        if not it.get("opening") or not it.get("sample"):
            p.append("missing opening/sample")
        mm = it.get("mindmap") or {}
        if len(mm.get("branches") or []) != 3:
            p.append("mindmap branches != 3")
    elif t == "read":
        if not it.get("words"):
            p.append("no words")
    elif t == "gkrecord":
        tb = it.get("table") or {}
        blanks = [c for row in tb.get("rows", []) for c in row if isinstance(c, dict) and c.get("blank")]
        ans = it.get("answers") or []
        if len(blanks) != 4 or len(ans) != 4:
            p.append("blanks %d answers %d" % (len(blanks), len(ans)))
        tt = toks(it.get("text", ""))
        for a in ans:
            if not in_text(str(a), tt):
                p.append("gkrecord answer not in text: %r" % a)
        for row in tb.get("rows", []):
            for c in row:
                if isinstance(c, dict) and c.get("alts"):
                    for a in c["alts"]:
                        if not in_text(str(a), tt):
                            p.append("gkrecord alt not in text: %r" % a)
    elif t == "gkretell":
        pts = it.get("points") or []
        if not (3 <= len(pts) <= 9):
            p.append("points count %d" % len(pts))
        if not it.get("opening") or not it.get("sample") or not it.get("table"):
            p.append("missing opening/sample/table")
        tb = it.get("table") or {}
        blanks = [c for row in tb.get("rows", []) for c in row if isinstance(c, dict) and c.get("blank")]
        if len(blanks) != 4:
            p.append("table blanks %d" % len(blanks))
    elif t == "gkqa":
        if it.get("read_id") not in reads:
            p.append("read_id missing: %s" % it.get("read_id"))
        if "?" not in it.get("question", ""):
            p.append("question without ?")
        if not it.get("ref_answers") or not it.get("keywords"):
            p.append("no ref_answers/keywords")
        tt = toks(it.get("text", ""))
        for g in it.get("keywords") or []:
            if not g or not any((x or "").strip() for x in g):
                p.append("empty keyword group")
            elif not any(in_text(x, tt) for x in g if x):
                p.append("keyword group not in text: %s" % json.dumps(g, ensure_ascii=False))
    else:
        p.append("unknown type")
    return p


def main():
    items = json.load(open(ITEMS, encoding="utf-8"))
    reads = set(it["id"] for it in items if it["type"] == "read")
    ids = collections.Counter(it["id"] for it in items)
    probs = {}
    for it in items:
        p = check(it, reads)
        if ids[it["id"]] > 1:
            p.append("duplicate id")
        if it.get("status", "ready") != "ready":
            p.append("status %s" % it.get("status"))
        if p:
            probs[it["id"]] = p
    # 重复题：同类型、同问题、同选项（跨素材）
    seen = collections.defaultdict(list)
    for it in items:
        if it["type"] not in ("choice", "qa", "gkqa"):
            continue
        key = (it["type"], re.sub(r"\W+", " ", (it.get("question") or "").lower()).strip(),
               json.dumps(it.get("options") or it.get("ref_answers") or "", ensure_ascii=False).lower(), it.get("text", "")[:80].lower())
        seen[key].append(it["id"])
    dups = {k: v for k, v in seen.items() if len(v) > 1}
    for k, v in dups.items():
        for iid in v:
            probs.setdefault(iid, []).append("duplicate question+answer: " + ",".join(x for x in v if x != iid))
    by_type = collections.Counter(it["type"] for it in items)
    print("items:", len(items), dict(by_type))
    print("items with problems:", len(probs))
    kinds = collections.Counter()
    for iid, ps in probs.items():
        for x in ps:
            kinds[re.sub(r":.*", "", x)] += 1
    for k, n in kinds.most_common():
        print("  %4d  %s" % (n, k))
    json.dump(probs, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("->", OUT)


if __name__ == "__main__":
    main()
