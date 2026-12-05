import urllib.request, urllib.error, json, time, re, os, glob
glm = re.search(r'[0-9a-fA-F]{16,}\.[A-Za-z0-9]{10,}|sk-[0-9a-zA-Z]{20,}', open(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt").read()).group(0)
def chat(url, key, model, base=None):
    t0 = time.time()
    body = {"model": model, "messages": [{"role": "user", "content": "用一句话介绍你自己，并说出你的型号"}], "max_tokens": 60}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=40); j = json.loads(r.read().decode())
        return "OK %.1fs %s | %s" % (time.time() - t0, j.get("model"), (j["choices"][0]["message"].get("content") or "")[:70].replace("\n", " "))
    except urllib.error.HTTPError as e:
        return "HTTP %s %s" % (e.code, e.read()[:140])
    except Exception as e:
        return "ERR %s %s" % (type(e).__name__, str(e)[:100])
print("== Zhipu free flash models (normal endpoint):")
for m in ("glm-5-flash", "glm-4.7-flash", "glm-4.5-flash", "glm-4-flash", "glm-4.7-flashx", "glm-5.4-flash", "glm-4.6-flash"):
    print("  ", m, "->", chat("https://open.bigmodel.cn/api/paas/v4/chat/completions", glm, m))
print("== Zhipu coding endpoint flash:")
for m in ("glm-5-flash", "glm-4.7-flash"):
    print("  ", m, "->", chat("https://open.bigmodel.cn/api/coding/paas/v4/chat/completions", glm, m))
# Volcano / Doubao
cfg = ""
for f in glob.glob(r"C:\D\CAIE_tool\LLM_Configs\VOLCANO\*"):
    try: cfg += open(f, encoding="utf-8", errors="replace").read()
    except Exception: pass
mk = re.findall(r'(?:ep-|doubao-)[0-9A-Za-z\.\-_]{6,}', cfg)
k = re.search(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', cfg)
print("== Volcano: model ids in config:", mk[:6], "key found:", bool(k))
if k:
    key = k.group(0)
    try:
        r = urllib.request.urlopen(urllib.request.Request("https://ark.cn-beijing.volces.com/api/v3/models", headers={"Authorization": "Bearer " + key}), timeout=30)
        j = json.loads(r.read().decode()); print("   ark models:", [m.get("id") or m.get("name") for m in j.get("data", [])][:15])
    except Exception as e:
        print("   ark list ERR", getattr(e, "code", ""), getattr(e, "read", lambda: b"")()[:150] if hasattr(e, "read") else e)
    for m in list(dict.fromkeys(mk))[:3]:
        print("  ", m, "->", chat("https://ark.cn-beijing.volces.com/api/v3/chat/completions", key, m))
