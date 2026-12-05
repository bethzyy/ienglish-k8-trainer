import urllib.request, urllib.error, json, time, re, base64
glm = re.search(r'[0-9a-fA-F]{16,}\.[A-Za-z0-9]{10,}|sk-[0-9a-zA-Z]{20,}', open(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt").read()).group(0)
dash = open(r"C:\D\CAIE_tool\LLM_Configs\ali\apikey.txt").read().strip()
def post(url, key, body, label):
    t0 = time.time()
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        print(label, "HTTP", e.code, e.read()[:200]); return
    except Exception as e:
        print(label, "ERR", type(e).__name__, str(e)[:160]); return
    ct = r.headers.get("Content-Type"); d = r.read()
    print(label, "OK", ct, len(d), "bytes %.1fs" % (time.time() - t0), (d[:60] if "json" in (ct or "") else d[:12]))
    if "json" in (ct or ""):
        j = json.loads(d)
        print("   json keys:", list(j.keys()), str(j)[:200])
        try:
            u = j["output"]["audio"]["url"]; a = urllib.request.urlopen(u, timeout=60).read(); print("   audio from url:", len(a), a[:12]); open("_tts_ali.wav", "wb").write(a)
        except Exception as e: print("   no audio url:", e)
    else:
        open("_tts_" + label.replace(" ", "_").replace("/", "_") + ".wav", "wb").write(d)
text = "同学你好！三分之四加上六分之一，先通分，再相加。"
for base in ("https://open.bigmodel.cn/api/paas/v4", "https://open.bigmodel.cn/api/coding/paas/v4"):
    for model, voice in (("cogtts", "tongtong"), ("glm-tts", "tongtong")):
        post(base + "/audio/speech", glm, {"model": model, "input": text, "voice": voice, "response_format": "wav"}, model + " " + base.split("/api/")[1])
post("https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation", dash,
     {"model": "qwen3-tts-flash", "input": {"text": text, "voice": "Cherry"}, "parameters": {"format": "wav"}}, "ali qwen3-tts-flash")
