import urllib.request, ssl, re, hashlib, os, time, zipfile, collections
ctx = ssl.create_default_context()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
url = "https://download.deepseek.com/apk/deepseek.apk"
out = r"C:\D\CAIE_tool\Downloads\deepseek_official.apk"
t0 = time.time()
r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60, context=ctx)
print("status", r.status, "final", r.geturl()[:140], "ctype", r.headers.get("Content-Type"), "len", r.headers.get("Content-Length"), "lm", r.headers.get("Last-Modified"))
with open(out, "wb") as f:
    while True:
        b = r.read(1 << 16)
        if not b: break
        f.write(b)
d = open(out, "rb").read()
print("downloaded", len(d), "bytes in %.1fs" % (time.time() - t0), "sha256", hashlib.sha256(d).hexdigest())
z = zipfile.ZipFile(out)
abis = collections.defaultdict(list)
for i in z.infolist():
    if i.filename.startswith("lib/"):
        p = i.filename.split("/")
        abis[p[1]].append((p[2], i.file_size))
for a, libs in abis.items():
    print(a, len(libs), "libs,", sum(s for _, s in libs) // 1024, "KB; biggest:", sorted(libs, key=lambda x: -x[1])[:6])
