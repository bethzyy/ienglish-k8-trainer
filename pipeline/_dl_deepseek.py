import urllib.request, ssl, re, hashlib, os, time
ctx = ssl.create_default_context()
UA = "Mozilla/5.0 (Linux; Android 7.0; 800x1280 Build/NRD90M; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/56.0.2924.87 Mobile Safari/537.36"
req = urllib.request.Request("https://a.app.qq.com/o/simple.jsp?pkgname=com.deepseek.chat", headers={"User-Agent": UA})
page = urllib.request.urlopen(req, timeout=20, context=ctx).read().decode("utf-8", "replace")
m = re.search(r'(https?://imtt[^"\'\s<>]+\.apk\?fsname=com\.deepseek\.chat_[0-9.]+\.apk)', page)
url = m.group(1)
print("url:", url)
# context around the download link: size / android version
i = page.find("com.deepseek.chat_")
seg = page[max(0, i - 1500): i + 400]
for k in re.findall(r'(?:大小|体积|版本|系统|安卓|Android)[^<>"\\]{0,40}', seg):
    print("ctx:", k)
out = r"C:\D\CAIE_tool\Downloads\deepseek_2.10.1_yyb.apk"
t0 = time.time()
r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60, context=ctx)
total = 0
with open(out, "wb") as f:
    while True:
        b = r.read(1 << 16)
        if not b: break
        f.write(b); total += len(b)
print("downloaded", total, "bytes in %.1fs" % (time.time() - t0), "ctype", r.headers.get("Content-Type"), "final", r.geturl()[:100])
h = hashlib.sha256(open(out, "rb").read()).hexdigest()
md5 = hashlib.md5(open(out, "rb").read()).hexdigest()
print("sha256", h); print("md5", md5, "(name hash 2D468EF0E5E04717098627AD1201C537 ->", "MATCH" if md5.upper() == "2D468EF0E5E04717098627AD1201C537" else "no match)")
