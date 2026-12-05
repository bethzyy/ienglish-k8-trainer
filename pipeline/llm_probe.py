# -*- coding: utf-8 -*-
"""测试 DeepSeek 接口通不通（不打印密钥）。用法：python llm_probe.py"""
import json, urllib.request, time

KEYS = [r"C:\D\CAIE_tool\LLM_Configs\deepseek\apikey.txt", r"C:\D\CAIE_tool\LLM_Configs\GLM\deepseek.key"]


def call(key, model):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply with exactly: OK"}], "max_tokens": 5}).encode()
    req = urllib.request.Request("https://api.deepseek.com/chat/completions", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode())
    return d["choices"][0]["message"]["content"].strip(), d.get("model"), round(time.time() - t0, 1)


for p in KEYS:
    try:
        key = open(p, encoding="utf-8").read().strip()
        print(p.split("LLM_Configs")[1], "len", len(key))
        for m in ("deepseek-chat", "deepseek-reasoner"):
            try:
                print("  ", m, "->", call(key, m))
            except Exception as e:
                print("  ", m, "ERR", str(e)[:120])
    except Exception as e:
        print(p, "ERR", e)
