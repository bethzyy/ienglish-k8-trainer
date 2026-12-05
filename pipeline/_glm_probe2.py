import urllib.request, urllib.error, json, time, re
glm = re.search(r'[0-9a-fA-F]{16,}\.[A-Za-z0-9]{10,}|sk-[0-9a-zA-Z]{20,}', open(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt").read()).group(0)
def stream(url, body, label):
    t0 = time.time(); first = None; content = ""; rs = 0; usage = None
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + glm, "Content-Type": "application/json"}, method="POST")
    try: r = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as e: print(label, "HTTP", e.code, e.read()[:160]); return
    for raw in r:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"): continue
        p = line[5:].strip()
        if p == "[DONE]": break
        j = json.loads(p)
        if j.get("usage"): usage = j["usage"]
        for ch in j.get("choices", []):
            d = ch.get("delta", {})
            if d.get("reasoning_content"): rs += 1
            if d.get("content"):
                if first is None: first = time.time() - t0
                content += d["content"]
    print("%s: first %s total %.1fs content_chars=%d reasoning_chunks=%d usage=%s" % (label, ("%.1fs" % first) if first else "none", time.time() - t0, len(content), rs, usage))
    print("    ", content[:110].replace("\n", " "))
q = [{"role": "system", "content": "你是初中生的学习助手，用简体中文大白话分步讲解。"}, {"role": "user", "content": "一个三角形三个内角的比是 1:2:3，最大的角是多少度？"}]
u = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
stream(u, {"model": "glm-4.7-flash", "messages": q, "stream": True, "max_tokens": 1500, "thinking": {"type": "disabled"}}, "4.7-flash no-think")
stream(u, {"model": "glm-4.7-flash", "messages": q, "stream": True, "max_tokens": 3000}, "4.7-flash think(default)")
stream(u, {"model": "glm-4.5-flash", "messages": q, "stream": True, "max_tokens": 1500, "thinking": {"type": "disabled"}}, "4.5-flash no-think")
stream("https://open.bigmodel.cn/api/coding/paas/v4/chat/completions", {"model": "glm-5.4", "messages": q, "stream": True, "max_tokens": 3000}, "5.4 coding plan")
