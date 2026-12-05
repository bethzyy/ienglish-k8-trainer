import urllib.request, ssl, sys, time
ctx = ssl.create_default_context()
tests = [
    ("apkpure", "https://d.apkpure.net/b/APK/com.deepseek.chat?version=latest"),
    ("apkpure-b", "https://d.apkpure.com/b/APK/com.deepseek.chat?version=latest"),
    ("yyb", "https://sj.qq.com/appdetail/com.deepseek.chat"),
    ("apkmirror", "https://www.apkmirror.com/apk/deepseek/deepseek-ai-assistant/"),
]
px = urllib.request.getproxies()
print("system proxies:", {k: v[:30] for k, v in px.items()})
for name, url in tests:
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"})
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        data = r.read(600)
        print(name, r.status, r.geturl()[:120], r.headers.get("Content-Type"), r.headers.get("Content-Length"), repr(data[:160]), "%.1fs" % (time.time() - t0))
    except Exception as e:
        print(name, "ERR", type(e).__name__, str(e)[:160], "%.1fs" % (time.time() - t0))
