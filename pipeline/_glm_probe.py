import urllib.request, json, time, re
key = re.search(r'[0-9a-fA-F]{16,}\.[A-Za-z0-9]{10,}|sk-[0-9a-zA-Z]{20,}', open(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt").read()).group(0)
url = "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions"
def stream(body, label):
    t0 = time.time(); first = None; content = ""; reasoning = 0; n = 0; usage = None
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=90)
    except Exception as e:
        print(label, "HTTP ERR", getattr(e, "code", "?"), getattr(e, "read", lambda: b"")()[:300]); return
    for raw in r:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"): continue
        payload = line[5:].strip()
        if payload == "[DONE]": break
        j = json.loads(payload)
        if j.get("usage"): usage = j["usage"]
        for ch in j.get("choices", []):
            d = ch.get("delta", {})
            if d.get("reasoning_content"): reasoning += 1
            if d.get("content"):
                if first is None: first = time.time() - t0
                content += d["content"]
            if ch.get("finish_reason"): fr = ch["finish_reason"]
        n += 1
    print("%s: first %.1fs total %.1fs chunks=%d reasoning_chunks=%d finish=%s usage=%s" % (label, first or -1, time.time() - t0, n, reasoning, locals().get("fr"), usage))
    print("   text:", content[:120].replace("\n", " "))
msgs = [{"role": "system", "content": "你是初中生的学习助手，用简体中文大白话分步讲解。"}, {"role": "user", "content": "3/4 + 1/6 等于多少？怎么算的？"}]
stream({"model": "glm-5.4", "messages": msgs, "stream": True, "max_tokens": 300}, "glm-5.4 plain")
stream({"model": "glm-5.4", "messages": msgs, "stream": True, "max_tokens": 600, "thinking": {"type": "enabled"}}, "glm-5.4 thinking")
