# -*- coding: utf-8 -*-
"""v2 服务端端到端自测：真题录音 → /api/transcribe → /api/grade（听后回答、听后转述），再核对错题本/报告接口。用法：python test_api_v2.py [port]"""
import json, os, sys, time, urllib.request
PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8766
BASE = "http://127.0.0.1:%d" % PORT
AUDIO = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer\content\audio"
ok_all = True


def post(path, body, raw=False):
    req = urllib.request.Request(BASE + path, data=body if raw else json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/octet-stream" if raw else "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8"))


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def check(name, cond, detail=""):
    global ok_all
    ok_all = ok_all and bool(cond)
    print(("PASS " if cond else "FAIL ") + name + ("  " + detail if detail else ""))


# 1) 听后回答：整段对话当录音，转写里应含答案关键词，评分应给满分或接近（--fast 跳过两个慢的识别步骤）
t0 = time.time()
if "--fast" not in sys.argv:
    r = post("/api/transcribe", open(AUDIO + r"\bj2013_g9.mp3", "rb").read(), raw=True)
    print("  transcribe %s dur=%s rms=%s words=%d %.1fs" % (r["id"] if "id" in r else "", r.get("dur"), r.get("rms"), len(r.get("words", [])), time.time() - t0))
    check("qa 转写非空", r.get("text"), r.get("text", "")[:80])
    g = post("/api/grade", {"type": "qa", "item_id": "bj2013_qa9", "transcript": r["text"], "words": r["words"], "duration": r["dur"], "mode": "practice"})
    print("  qa grade:", json.dumps(g, ensure_ascii=False)[:300])
    check("qa 评分命中关键词", g.get("score", 0) >= 2 or g.get("percent", 0) >= 80, "score=%s" % g.get("score"))

    # 2) 听后转述：独白本身当学生录音 → 要点应基本全覆盖
    t0 = time.time()
    r2 = post("/api/transcribe", open(AUDIO + r"\bj2016_g14.mp3", "rb").read(), raw=True)
    print("  transcribe dur=%s words=%d %.1fs" % (r2.get("dur"), len(r2.get("words", [])), time.time() - t0))
    g2 = post("/api/grade", {"type": "retell", "item_id": "bj2016_rt14", "transcript": r2["text"], "words": r2["words"], "duration": r2["dur"], "mode": "practice"})
    print("  retell grade:", json.dumps(g2, ensure_ascii=False)[:400])
    pts = g2.get("points") or []
    hit = sum(1 for p in pts if p.get("hit"))
    check("retell 要点覆盖 ≥ 80%", not pts or hit >= 0.8 * len(pts), "%d/%d score=%s" % (hit, len(pts), g2.get("score")))

# 3) 静音 / 太短
g3 = post("/api/grade", {"type": "qa", "item_id": "bj2013_qa9", "transcript": "", "words": [], "duration": 3, "mode": "practice"})
check("空转写不加分", g3.get("unrecognized") or g3.get("score", 1) == 0, json.dumps(g3, ensure_ascii=False)[:120])

# 4) 错题本 / 报告 / 真题
w = get("/api/wrongbook"); check("错题本接口", isinstance(w, list), "%d 条" % len(w))
h = get("/api/home"); check("报告接口", "by_type" in h and all(k in h["by_type"] for k in ("choice", "qa", "retell", "read")), json.dumps(h["by_type"])[:160])
ps = get("/api/papers"); check("真题接口 ≥ 18 份", len(ps) >= 18, "%d 份" % len(ps))
for t in ("choice", "qa", "retell", "read"):
    its = get("/api/items?type=%s&count=10" % t)
    total = h["items"].get(t, 0) if isinstance(h.get("items"), dict) else 0
    check("题库 %s 取到 %d 题" % (t, len(its)), len(its) >= min(10, total) and all(i.get("audio") for i in its if t != "read"))

# 5) 高考题型：听后记录（打分必须精确）、回答问题（同一篇短文 3 问）、转述（表格要点）
recs = get("/api/items?type=gkrecord&count=99")
check("题库 gkrecord ≥ 10 篇", len(recs) >= 10 and all(r.get("table") and len(r.get("answers", [])) == 4 and r.get("audio") for r in recs), "%d 篇" % len(recs))
if recs:
    rc = recs[0]
    g = post("/api/grade", {"type": "gkrecord", "item_id": rc["id"], "answers": [a.upper() for a in rc["answers"]], "mode": "exam", "exam_id": "TEST_GK"})
    check("gkrecord 全对（大小写不同）= 6 分", g.get("score") == 6 and all(c["correct"] for c in g.get("cells", [])), json.dumps(g, ensure_ascii=False)[:160])
    g = post("/api/grade", {"type": "gkrecord", "item_id": rc["id"], "answers": ["", "zzz", rc["answers"][2], "12"], "mode": "practice"})
    check("gkrecord 部分对 = 1.5 分", g.get("score") == 1.5 and [c["correct"] for c in g["cells"]] == [False, False, True, False], json.dumps(g.get("cells"), ensure_ascii=False)[:160])
    rt = get("/api/item?type=gkretell&id=gk_rt_" + rc["asset"])
    if not rt.get("error"):
        g = post("/api/grade", {"type": "gkretell", "item_id": rt["id"], "transcript": rt["opening"] + " " + rt["sample"], "words": [], "duration": 90, "mode": "exam", "exam_id": "TEST_GK"})
        check("gkretell 范文当转述 ≥ 6 分 / 9", g.get("score", 0) >= 6, "score=%s hits=%s" % (g.get("score"), g.get("hit_ids")))
qs = get("/api/items?type=gkqa&count=3&bygroup=same")
check("gkqa 同一篇短文 3 问", len(qs) == 3 and len(set(q["read_id"] for q in qs)) == 1, "%d 问 %s" % (len(qs), [q["read_id"] for q in qs]))
if qs:
    g = post("/api/grade", {"type": "gkqa", "item_id": qs[0]["id"], "transcript": qs[0]["ref_answers"][0], "words": [], "duration": 8, "mode": "exam", "exam_id": "TEST_GK"})
    check("gkqa 参考答案当回答 = 2 分", g.get("score") == 2, json.dumps(g, ensure_ascii=False)[:160])
    rd = get("/api/item?type=read&id=" + qs[0]["read_id"])
    check("gkqa 对应的朗读短文存在", bool(rd.get("text")), rd.get("error", "")[:60])
ex = get("/api/exam?id=TEST_GK")
check("高考成绩单 kind=gaokao", ex.get("kind") == "gaokao" and "gkrecord" in ex.get("sections", {}), json.dumps({k: [s["score"], s["full"]] for k, s in ex.get("sections", {}).items()}))
print("RESULT:", "PASS" if ok_all else "FAIL")
try:  # 自测留下的记录不能算到用户头上（今天练了几次 / 错题本）
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clean_selftest
    print("cleanup:", clean_selftest.clean())
except Exception as e:
    print("cleanup failed:", e)
