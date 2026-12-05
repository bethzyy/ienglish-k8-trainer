import urllib.request, json, time, re
key = re.search(r'sk-[0-9a-zA-Z]{20,}', open(r"C:\D\CAIE_tool\LLM_Configs\deepseek\apikey.txt").read()).group(0)
def call(path, body=None, stream=False):
    req = urllib.request.Request("https://api.deepseek.com" + path, data=(json.dumps(body).encode() if body else None),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST" if body else "GET")
    return urllib.request.urlopen(req, timeout=60)
try:
    r = call("/models")
    d = json.loads(r.read().decode())
    print("models:", [m.get("id") for m in d.get("data", [])])
except Exception as e:
    print("models ERR", type(e).__name__, str(e)[:200], getattr(e, "read", lambda: b"")()[:300])
t0 = time.time()
try:
    r = call("/chat/completions", {"model": "deepseek-chat", "messages": [{"role": "system", "content": "你是小学生的学习助手，回答要简单易懂。"}, {"role": "user", "content": "3/4 + 1/6 等于多少？怎么算的？"}], "stream": True, "max_tokens": 200}, True)
    first = None; n = 0
    for line in r:
        line = line.decode("utf-8", "replace").strip()
        if not line.startswith("data:"): continue
        payload = line[5:].strip()
        if payload == "[DONE]": break
        j = json.loads(payload)
        delta = j["choices"][0].get("delta", {})
        if first is None and (delta.get("content") or delta.get("reasoning_content")):
            first = time.time() - t0
        n += 1
        if n <= 3: print("chunk:", json.dumps(delta, ensure_ascii=False)[:160])
    print("deepseek-chat stream ok: first token %.1fs total %.1fs chunks=%d" % (first or -1, time.time() - t0, n))
except Exception as e:
    print("chat ERR", type(e).__name__, str(e)[:200], getattr(e, "read", lambda: b"")()[:300])
