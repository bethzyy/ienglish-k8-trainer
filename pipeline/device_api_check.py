# -*- coding: utf-8 -*-
"""学习机独立版 APK 内置服务器的接口自检（电脑上跑，adb forward 到学习机的 127.0.0.1:8766）。
用法：python device_api_check.py [--wav x.wav]   （--wav 给了就测 /api/transcribe 识别）"""
import io, json, os, subprocess, sys, time, urllib.request, wave

ADB = r"C:\D\CAIE_tool\platform-tools\adb.exe"
SER = "192.168.31.250:5555"
PORT = 18766
BASE = "http://127.0.0.1:%d" % PORT
HERE = os.path.dirname(os.path.abspath(__file__))


def sh(*args, timeout=30):
    return subprocess.run([ADB, "-s", SER] + list(args), capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace").stdout


def get(path, raw=False):
    t0 = time.time()
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        data = r.read()
        hdrs = dict(r.headers)
    dt = time.time() - t0
    if raw:
        return data, hdrs, dt
    return json.loads(data.decode("utf-8")), hdrs, dt


def post(path, body, ctype="application/json"):
    t0 = time.time()
    req = urllib.request.Request(BASE + path, data=body if isinstance(body, bytes) else json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": ctype}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    dt = time.time() - t0
    try:
        return json.loads(data.decode("utf-8")), dt
    except Exception:
        return {"_raw": data[:200].decode("utf-8", "replace")}, dt


def main():
    sh("forward", "--remove", "tcp:%d" % PORT)
    out = sh("forward", "tcp:%d" % PORT, "tcp:8766")
    print("forward:", out.strip())
    ok = True
    for p in ["/", "/app.js", "/style.css"]:
        data, h, dt = get(p, raw=True)
        print("%-12s %7d B  %-28s %.2fs" % (p, len(data), h.get("Content-Type"), dt))
        ok &= len(data) > 100
    h, _, dt = get("/api/health")
    print("health:", json.dumps(h, ensure_ascii=False), "%.2fs" % dt)
    home, _, dt = get("/api/home")
    print("home:", json.dumps({k: home.get(k) for k in ("today", "streak", "wrong_open", "ver", "items")}, ensure_ascii=False), "%.2fs" % dt)
    for q in ["/api/items?type=choice&count=6", "/api/items?type=qa&count=5", "/api/items?type=retell&count=1", "/api/items?type=read&count=1",
              "/api/items?type=qa&count=6&bygroup=1&prefer=bj", "/api/items?type=gkqa&count=3&bygroup=same", "/api/items?type=gkrecord&count=99"]:
        items, _, dt = get(q)
        ids = [it.get("id") for it in items] if isinstance(items, list) else items
        print("%-45s -> %s %s %.2fs" % (q, len(ids) if isinstance(ids, list) else ids, ids[:6] if isinstance(ids, list) else "", dt))
    ex, _, dt = get("/api/exams")
    wb, _, dt = get("/api/wrongbook")
    print("exams:", len(ex), "wrongbook:", len(wb) if isinstance(wb, list) else wb)
    items, _, _ = get("/api/items?type=read&count=1")
    audio = (items[0].get("audio") or "").lstrip("/")
    if audio:
        data, h, dt = get("/" + audio, raw=True)
        print("audio %-30s %7d B  %s  %.2fs" % (audio, len(data), h.get("Content-Type"), dt))
        ok &= len(data) > 10000
    # 识别
    wav = None
    if "--wav" in sys.argv:
        wav = sys.argv[sys.argv.index("--wav") + 1]
    elif os.path.exists(os.path.join(HERE, "_test.wav")):
        wav = os.path.join(HERE, "_test.wav")
    if wav:
        pcm = open(wav, "rb").read()
        t0 = time.time()
        r, dt = post("/api/transcribe", pcm, "audio/wav")
        print("transcribe: %.1fs %s" % (dt, json.dumps(r, ensure_ascii=False)[:300]))
        if r.get("text"):
            qa, _, _ = get("/api/items?type=qa&count=1")
            # 用朗读题测 /api/grade（不记入统计的做法：先记后删——这里只看返回结构）
            g, dt = post("/api/grade", {"type": "read", "item_id": items[0]["id"], "transcript": r["text"], "words": r["words"], "duration": r.get("dur", 0), "mode": "practice", "exam_id": ""})
            print("grade(read): %.1fs %s" % (dt, json.dumps({k: g.get(k) for k in ("score", "full", "band", "coverage", "wpm", "pauses3", "unrecognized", "error", "feedback")}, ensure_ascii=False)[:300]))
            print("NOTE: 这条 practice 记录已写进学习机数据库，测完要清（run-as 拷库改或用界面重置）")
    print("OK" if ok else "FAIL")
    sh("forward", "--remove", "tcp:%d" % PORT)


if __name__ == "__main__":
    main()
