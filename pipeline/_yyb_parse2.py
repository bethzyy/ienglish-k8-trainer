import urllib.request, ssl, re, html, time
ctx = ssl.create_default_context()
UA = "Mozilla/5.0 (Linux; Android 7.0; 800x1280 Build/NRD90M; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/56.0.2924.87 Mobile Safari/537.36"
for url in ("https://a.app.qq.com/o/simple.jsp?pkgname=com.deepseek.chat",
            "https://sj.qq.com/appdetail/com.deepseek.chat?pkgname=com.deepseek.chat"):
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        page = r.read().decode("utf-8", "replace")
        print(url, r.status, len(page), "%.1fs" % (time.time() - t0))
        open("_yyb_page2.html", "w", encoding="utf-8").write(page)
        for mm in re.finditer(r'https?://[^"\'\s<>]+\.apk[^"\'\s<>]*', page):
            print("APK URL:", html.unescape(mm.group(0))[:300])
        for mm in re.finditer(r'(download_?url|apk_?url|downUrl|downloadUrl)["\']?\s*[:=]\s*["\']([^"\']{10,300})', page):
            print("field:", mm.group(1), "=>", mm.group(2)[:300])
        for mm in re.finditer(r'(minSdk[A-Za-z_]*|versionName|version_name|androidVersion)["\']?\s*[:=]\s*["\']?([^"\',}<]{1,30})', page):
            print("meta:", mm.group(1), "=>", mm.group(2))
    except Exception as e:
        print(url, "ERR", type(e).__name__, str(e)[:160])
