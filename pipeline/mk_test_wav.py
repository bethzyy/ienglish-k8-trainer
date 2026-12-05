import json, subprocess, os
items = json.load(open('content/items.json', encoding='utf-8'))
it = next(i for i in items if i['id'] == 'voa_l1_01_1_qa1')
src = os.path.join('content', 'audio', os.path.basename(it['audio'])).replace('/', os.sep)
print(src, os.path.exists(src))
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-ac', '1', '-ar', '16000', '-sample_fmt', 's16', 'tools/_test.wav'], check=True)
import wave
w = wave.open('tools/_test.wav'); print('wav', w.getnframes() / w.getframerate(), 's', w.getnchannels(), 'ch', w.getframerate())
print('TEXT:', it['text'][:200])
