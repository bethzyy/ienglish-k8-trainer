import urllib.request, ssl, re, html
ctx = ssl.create_default_context()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
def get(url, t=25):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=t, context=ctx)
    return r.geturl(), r.read().decode("utf-8", "replace")
seen = set()
try:
    fu, p = get("https://www.deepseek.com/download/")
    print("official download page:", fu, len(p))
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', p)
    print(" scripts:", [s[-45:] for s in srcs])
    all_links = set(re.findall(r'href="([^"]+)"', p))
    print(" html links:", [l for l in all_links if not l.startswith('/_next')][:40])
    texts = re.findall(r'<h[12][^>]*>(.*?)</h[12]>', p)
    print(" headings:", [re.sub(r'<[^>]+>', '', x)[:80] for x in texts[:8]])
    for s in srcs:
        ju = s if s.startswith("http") else "https://www.deepseek.com" + s
        try:
            _, js = get(ju)
        except Exception as e:
            print(" JS ERR", ju[-40:], e); continue
        for m in re.finditer(r'https?://[^"\'\\\s<>]{0,200}', js):
            u = m.group(0)
            if re.search(r'\.apk|download\.deepseek|app\.qq|myapp|huawei|appgallery|xiaomi|mi\.com|oppo|vivo|coolapk|taptap|apps\.apple|play\.google|store\.steam', u, re.I) and u not in seen:
                seen.add(u); print("  ", u[:220])
except Exception as e:
    print("ERR", type(e).__name__, e)
