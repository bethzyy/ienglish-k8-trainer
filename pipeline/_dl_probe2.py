import urllib.request, ssl, re, html, time
ctx = ssl.create_default_context()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
def get(url, n=None, ua=UA, t=20):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=t, context=ctx)
    d = r.read()
    return r.geturl(), r.headers.get("Content-Type"), d
# 1) Xiaomi store
for u in ("https://app.mi.com/details?id=com.deepseek.chat", "https://app.mi.com/searchAll?keywords=DeepSeek"):
    try:
        fu, ct, d = get(u)
        p = d.decode("utf-8", "replace")
        print("MI", u, "->", fu, ct, len(p))
        for m in re.finditer(r'(https?://[^"\'\s<>]+\.apk[^"\'\s<>]*)', p):
            print("   APK:", html.unescape(m.group(1))[:200])
        for m in re.finditer(r'href="(/download/\d+[^"]*)"', p):
            print("   DL:", m.group(1))
        for m in re.finditer(r'(应用宝|大小|版本)[^<]{0,60}', p):
            s = m.group(0)
            if 'DeepSeek' in p: pass
        m = re.search(r'com\.deepseek\.chat[^<]{0,200}', p)
        print("   ctx:", re.sub(r"\s+", " ", p[max(0, p.find("com.deepseek.chat") - 300): p.find("com.deepseek.chat") + 500])[:700] if "com.deepseek.chat" in p else "no pkg in page")
    except Exception as e:
        print("MI", u, "ERR", type(e).__name__, str(e)[:120])
# 2) official site JS bundles
for u in ("https://www.deepseek.com/", "https://chat.deepseek.com/downloads"):
    try:
        fu, ct, d = get(u)
        p = d.decode("utf-8", "replace")
        srcs = re.findall(r'<script[^>]+src="([^"]+)"', p)
        links = re.findall(r'href="([^"]+)"', p)
        print("OFFICIAL", u, "->", len(p), "scripts:", srcs[:8])
        print("   links w/ apk/download:", [l for l in links if re.search(r'apk|download|\.apk|apps\.apple|play\.google', l, re.I)][:10])
        for s in srcs[:8]:
            ju = s if s.startswith("http") else ("https://www.deepseek.com" if s.startswith("/") else "https://www.deepseek.com/" + s)
            try:
                _, _, js = get(ju, t=25)
                t = js.decode("utf-8", "replace")
                hits = set(re.findall(r'[^"\'\s]{0,120}\.apk[^"\'\s]{0,40}', t))
                hits2 = set(re.findall(r'https?://[^"\'\s]*(?:download\.deepseek|cdn[^"\'\s]*deepseek)[^"\'\s]*', t))
                if hits or hits2: print("   JS", ju[-50:], "APK hits:", list(hits)[:6], list(hits2)[:6])
            except Exception as e:
                print("   JS ERR", ju[-50:], type(e).__name__, str(e)[:80])
    except Exception as e:
        print("OFFICIAL", u, "ERR", type(e).__name__, str(e)[:120])
