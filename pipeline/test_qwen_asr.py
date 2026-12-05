import base64, json, time, urllib.request, os, subprocess, io, wave
import re; key = re.search(r'sk-[0-9a-f]{20,}', open(os.path.join(os.environ['TEMP'], 'k8_dashscope_key.txt')).read()).group(0)
items = json.load(open('content/items.json', encoding='utf-8'))
def wav16(path):
    tmp = os.path.join(os.environ['TEMP'], 'k8_asr_tmp.wav'); subprocess.run(['ffmpeg','-y','-loglevel','error','-i',path,'-ac','1','-ar','16000','-sample_fmt','s16',tmp], check=True); return open(tmp,'rb').read()
def asr(wav, lang='en'):
    body = {"model": "qwen3-asr-flash",
            "input": {"messages": [{"role": "user", "content": [{"audio": "data:audio/wav;base64," + base64.b64encode(wav).decode()}]}]},
            "parameters": {"asr_options": {"enable_itn": True}}}
    if lang: body["parameters"]["asr_options"]["language"] = lang
    req = urllib.request.Request("https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation", data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    t0 = time.time()
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=120).read().decode())
    except urllib.error.HTTPError as e:
        return "HTTP %s %s" % (e.code, e.read().decode()[:300]), time.time() - t0
    dt = time.time() - t0
    try:
        return r["output"]["choices"][0]["message"]["content"][0]["text"], dt
    except Exception:
        return json.dumps(r, ensure_ascii=False)[:400], dt
for iid in ["voa_l1_01_1_qa1", "voa_l1_41_3_ch1", "rd_20", "bj2015_rt95"]:
    it = next(i for i in items if i['id'] == iid)
    w = wav16(os.path.join('content', 'audio', os.path.basename(it['audio'])))
    dur = len(w) / 32000
    txt, dt = asr(w)
    print("%-18s %5.1fs -> %5.1fs | %s" % (iid, dur, dt, (txt if isinstance(txt, str) else txt)[:230]))
    print("   REF:", (it.get('text') or it.get('passage') or it.get('script') or '')[:230].replace('\n', ' '))
