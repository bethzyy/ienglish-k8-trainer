import urllib.request, ssl, re, json, html
ctx = ssl.create_default_context()
req = urllib.request.Request("https://sj.qq.com/appdetail/com.deepseek.chat", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"})
page = urllib.request.urlopen(req, timeout=20, context=ctx).read().decode("utf-8", "replace")
open("_yyb_page.html", "w", encoding="utf-8").write(page)
m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
if m:
    d = json.loads(m.group(1))
    s = json.dumps(d, ensure_ascii=False)
    print("NEXT_DATA len", len(s))
    for k in ("apkUrl", "apk_url", "downloadUrl", "download_url", "fileSize", "versionName", "version_name", "minSdkVersion", "minSdk", "apkSize", "md5", "sha256", "developerName"):
        for mm in re.finditer(r'"%s":\s*("?[^",}]*"?)' % k, s):
            print(k, "=>", mm.group(1)[:300]); break
    for mm in re.finditer(r'https?://[^"\s]+\.apk[^"\s]*', s):
        print("APK URL:", html.unescape(mm.group(0))[:400])
else:
    print("no NEXT_DATA")
    for mm in re.finditer(r'https?://[^"\s]+\.apk[^"\s]*', page):
        print("APK URL in page:", html.unescape(mm.group(0))[:400])
