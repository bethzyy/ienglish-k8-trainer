# -*- coding: utf-8 -*-
"""服务端端到端自测：用真实音频当“学生的录音”，走 /api/transcribe → /api/grade 全流程。
用法：python test_api.py [port]   （默认 8767）"""
import os, sys, json, time, urllib.request

PORT = sys.argv[1] if len(sys.argv) > 1 else "8767"
BASE = "http://127.0.0.1:%s" % PORT
C = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer\content"
fails = []


def post(path, body):
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request(BASE + path, data=body, method="POST"), timeout=900)
        return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "error": e.read().decode("utf-8", "replace")[:300]}


def transcribe(path):
    t = time.time()
    j = post("/api/transcribe", open(path, "rb").read())
    j["_t"] = time.time() - t
    return j


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("  " + str(info)[:200] if info else ""), flush=True)
    if not cond:
        fails.append(name)


def main():
    # 1. 噪音样本 → 应判为没识别到（K8 麦克风底噪实测 rms≈665，这里合成同电平的噪音）
    noise = os.path.join(os.environ["TEMP"], "trainer_debug", "noise_k8.wav")
    if not os.path.exists(noise):
        import numpy as np, wave
        os.makedirs(os.path.dirname(noise), exist_ok=True)
        x = np.random.default_rng(1).normal(0, 665, 16000 * 3)
        with wave.open(noise, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(x.astype("<i2").tobytes())
    if os.path.exists(noise):
        j = transcribe(noise)
        check("噪音样本不产生识别文本", j.get("silent") or not j.get("text"), (j.get("rms"), j.get("dur"), j.get("text")))
    # 2. 听后回答：用原对话当回答
    tr = transcribe(os.path.join(C, "audio", "bj2013_g5.mp3"))
    check("转写 2013 g5", "lunch" in tr.get("text", "").lower(), (round(tr["_t"], 1), tr.get("dur"), tr["text"][:80]))
    g = post("/api/grade", {"type": "qa", "item_id": "bj2013_qa5", "mode": "practice", "transcript": tr["text"], "words": tr["words"], "duration": tr["dur"]})
    check("qa5 命中 lunch", "lunch" in " ".join(g.get("hits", [])) or g.get("score", 0) >= 1, {k: g.get(k) for k in ("score", "band", "hits", "missing", "hits_cn", "issues")})
    # 3. 听后转述：用原独白当转述
    tr2 = transcribe(os.path.join(C, "audio", "bj2013_g14.mp3"))
    g2 = post("/api/grade", {"type": "retell", "item_id": "bj2013_rt14", "mode": "practice", "transcript": tr2["text"], "words": tr2["words"], "duration": tr2["dur"]})
    check("retell 原文当转述 ≥ 7 分", g2.get("score", 0) >= 7, {k: g2.get(k) for k in ("score", "band", "hit_ids", "opening_hit", "extras", "sentence_ratio", "issues", "glm_error")})
    # 4. 空回答 → unrecognized
    g3 = post("/api/grade", {"type": "qa", "item_id": "bj2013_qa5", "mode": "practice", "transcript": "", "words": [], "duration": 0})
    check("空识别 → unrecognized", g3.get("unrecognized") is True, g3)
    # 5. 选择题判分
    g4 = post("/api/grade", {"type": "choice", "item_id": "bj2013_q5", "mode": "practice", "answer": "A"})
    g5 = post("/api/grade", {"type": "choice", "item_id": "bj2013_q5", "mode": "practice", "answer": "B"})
    check("choice A 对 B 错", g4.get("correct") is True and g5.get("correct") is False, (g4.get("score"), g5.get("score"), g5.get("explain")))
    # 6. 错题本与首页统计
    wb = json.loads(urllib.request.urlopen(BASE + "/api/wrongbook", timeout=30).read())
    check("错题本有记录", any(w["item_id"] == "bj2013_q5" for w in wb), [(w["type"], w["item_id"], w["wrong_count"]) for w in wb])
    home = json.loads(urllib.request.urlopen(BASE + "/api/home", timeout=30).read())
    check("首页统计今天有练习", home["today"]["count"] >= 4, home["today"])
    # 7. 抽题：选择题按组
    its = json.loads(urllib.request.urlopen(BASE + "/api/items?type=choice&count=6", timeout=30).read())
    gs = {}
    for it in its:
        gs.setdefault(it["group"], []).append(it["id"])
    check("选择题按组抽题", all(len(v) >= 2 or k in ("bj2013_g95",) for k, v in gs.items()), gs)
    print("\nRESULT:", "PASS" if not fails else "FAIL %s" % fails)


if __name__ == "__main__":
    main()
