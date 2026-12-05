# -*- coding: utf-8 -*-
"""检查音频静态服务的 ETag/304 行为。用法：python check_etag.py [音频文件名]"""
import sys, os, urllib.request, urllib.error

name = sys.argv[1] if len(sys.argv) > 1 else "zt_chongqing_2016_06.mp3"
u = "http://127.0.0.1:8766/audio/%s?v=test" % name
r = urllib.request.urlopen(u, timeout=10)
et = r.headers["ETag"]
print("200 ETag", et, "len", r.headers["Content-Length"], "CC", r.headers["Cache-Control"])
req = urllib.request.Request(u, headers={"If-None-Match": et})
try:
    print("revalidate ->", urllib.request.urlopen(req, timeout=10).status, "(should be 304)")
except urllib.error.HTTPError as e:
    print("revalidate ->", e.code, "(should be 304)")
req = urllib.request.Request(u, headers={"If-None-Match": '"stale"'})
print("stale ->", urllib.request.urlopen(req, timeout=10).status, "(should be 200)")
req = urllib.request.Request(u, headers={"Range": "bytes=0-99"})
r = urllib.request.urlopen(req, timeout=10)
print("range ->", r.status, r.headers["Content-Range"], "(should be 206)")
