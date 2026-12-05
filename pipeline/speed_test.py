import json, time, urllib.request, subprocess, wave
ADB = r"C:\D\CAIE_tool\platform-tools\adb.exe"; SER = "192.168.31.250:5555"
subprocess.run([ADB, "-s", SER, "forward", "tcp:18766", "tcp:8766"], capture_output=True)
pcm = open(r"tools\_test.wav", "rb").read()
for i in range(2):
    t0 = time.time()
    req = urllib.request.Request("http://127.0.0.1:18766/api/transcribe", data=pcm, headers={"Content-Type": "audio/wav"}, method="POST")
    r = json.loads(urllib.request.urlopen(req, timeout=300).read().decode("utf-8"))
    print("run %d: %.1fs dur=%s words=%d text=%r" % (i, time.time() - t0, r.get("dur"), len(r.get("words", [])), r.get("text")[:160]))
# 短音频（前 6 秒）测速度
w = wave.open(r"tools\_test.wav"); w.setpos(0); frames = w.readframes(6 * 16000); 
import io
buf = io.BytesIO(); ww = wave.open(buf, "wb"); ww.setnchannels(1); ww.setsampwidth(2); ww.setframerate(16000); ww.writeframes(frames); ww.close()
short = buf.getvalue()
t0 = time.time()
req = urllib.request.Request("http://127.0.0.1:18766/api/transcribe", data=short, headers={"Content-Type": "audio/wav"}, method="POST")
r = json.loads(urllib.request.urlopen(req, timeout=300).read().decode("utf-8"))
print("short 6s: %.1fs dur=%s text=%r" % (time.time() - t0, r.get("dur"), r.get("text")))
