# -*- coding: utf-8 -*-
"""测试智谱 GLM-ASR：拿几段已知原文的音频（VOA 字幕是标准答案），看准确率、延迟、返回格式。"""
import json, time, subprocess, os, sys, urllib.request, uuid, mimetypes
C = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer\content"
KEY = open(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt", encoding="utf-8").read().strip()
URL = "https://open.bigmodel.cn/api/paas/v4/audio/transcriptions"

def asr(path, model="glm-asr", extra=None):
    b = uuid.uuid4().hex
    fields = {"model": model}
    if extra: fields.update(extra)
    body = b""
    for k, v in fields.items():
        body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode()
    data = open(path, "rb").read()
    body += ("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n" % (b, os.path.basename(path), "audio/wav")).encode() + data + ("\r\n--%s--\r\n" % b).encode()
    req = urllib.request.Request(URL, data=body, headers={"Authorization": "Bearer " + KEY, "Content-Type": "multipart/form-data; boundary=" + b})
    t = time.time()
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.loads(r.read().decode())
    return out, time.time() - t

items = json.load(open(os.path.join(C, "items.json"), encoding="utf-8"))
ids = sys.argv[1:] or ["voa_l1_01_1_qa1", "voa_l1_10_2_qa1", "bj2013_qa12", "zt_chongqing_2016_02_qa1"]
for iid in ids:
    it = next(i for i in items if i["id"] == iid)
    mp3 = os.path.join(C, "audio", it["audio"])
    wav = os.path.join(os.environ["TEMP"], "asr_" + iid + ".wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", "16000", wav], check=True)
    out, dt = asr(wav)
    print("=== %s (%.1fs audio) %.1fs" % (iid, float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav], capture_output=True, text=True).stdout.strip() or 0), dt))
    print("REF:", it["text"])
    print("ASR:", json.dumps(out, ensure_ascii=False)[:600])
