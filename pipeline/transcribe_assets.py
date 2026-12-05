# -*- coding: utf-8 -*-
"""把研究阶段下载的整段 mp3 转成带词级时间戳的 JSON，供切分/对齐用。
用法：python transcribe_assets.py [--model small.en|base.en] [--only VOA_L1|VOA_L2|BJ|OTHER] [--force]
输出：english-trainer/content/transcripts/<集合>/<同名>.json

两类文件两种策略：
- VOA（短、语流密集）：整文件 VAD + whisper，段级+词级时间戳。
- 真题录音（长、开头有音乐、题间有长静音、中文提示）：先用 silero VAD 切出“话轮”（间隔 <1.5s 合并），
  再逐话轮转写 —— 避免 whisper 在静音/音乐窗口里跑满 token、时间戳被拉长（实测慢 10 倍且时间不准）。
"""
import os, sys, json, glob, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import fastwhisper  # 提速补丁：特征只补到 3 秒整数倍，短话轮不再各等 6 秒
from faster_whisper.audio import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

ROOT = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer"
SRC = os.path.join(ROOT, "research", "audio")
OUT = os.path.join(ROOT, "content", "transcripts")
SETS = {
    "VOA_L1": os.path.join(SRC, "VOA-LetsLearnEnglish", "L1"),
    "VOA_L2": os.path.join(SRC, "VOA-LetsLearnEnglish", "L2"),
    "BJ": os.path.join(SRC, "北京中考英语听力_hxen"),
    "OTHER": os.path.join(SRC, "其他省市中考英语听力_hxen"),
}


def utterances(audio, sr=16000, merge_gap=1.5, min_dur=0.3):
    ts = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=500, speech_pad_ms=60))
    utts = []
    for t in ts:
        s, e = t["start"] / sr, t["end"] / sr
        if utts and s - utts[-1][1] < merge_gap:
            utts[-1][1] = e
        else:
            utts.append([s, e])
    return [u for u in utts if u[1] - u[0] >= min_dur]


def transcribe_long(model, audio):
    data = []
    for s, e in utterances(audio):
        clip = audio[int(s * 16000):int(e * 16000)]
        if len(clip) < 16000:  # 不足 1 秒：补零到 1 秒，避免 whisper 报错
            import numpy as np
            clip = np.concatenate([clip, np.zeros(16000 - len(clip), dtype=clip.dtype)])
        segs, info = model.transcribe(clip, language="en", beam_size=5, temperature=0, condition_on_previous_text=False,
                                      word_timestamps=True, vad_filter=False, initial_prompt="English listening test. ")
        for sg in segs:
            words = [{"w": w.word, "s": round(w.start + s, 2), "e": round(w.end + s, 2)} for w in (sg.words or [])]
            data.append({"start": round(sg.start + s, 2), "end": round(sg.end + s, 2), "text": sg.text.strip(),
                         "nsp": round(float(sg.no_speech_prob), 2), "utt": [round(s, 2), round(e, 2)], "words": words})
    return data


def main():
    args = sys.argv[1:]
    model_name = args[args.index("--model") + 1] if "--model" in args else "small.en"
    only = args[args.index("--only") + 1] if "--only" in args else None
    names = [x for x in args[args.index("--names") + 1].split(",") if x] if "--names" in args else None  # 只跑文件名含这些片段的
    force = "--force" in args
    model = fastwhisper.load_model(model_name)
    for key, folder in SETS.items():
        if only and key != only:
            continue
        mp3s = sorted(glob.glob(os.path.join(folder, "*.mp3")))
        for mp3 in mp3s:
            name = os.path.splitext(os.path.basename(mp3))[0]
            if names and not any(x in name for x in names):
                continue
            dst = os.path.join(OUT, key, name + ".json")
            if os.path.exists(dst) and not force:
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            t = time.time()
            audio = decode_audio(mp3)
            dur = len(audio) / 16000
            if key.startswith("VOA"):
                segs, info = model.transcribe(mp3, language="en", beam_size=5, vad_filter=True, temperature=0,
                                              condition_on_previous_text=False, word_timestamps=True, initial_prompt="English listening test. ")
                data = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(), "nsp": round(float(s.no_speech_prob), 2),
                         "words": [{"w": w.word, "s": round(w.start, 2), "e": round(w.end, 2)} for w in (s.words or [])]} for s in segs]
                mode = "segments"
            else:
                data = transcribe_long(model, audio)
                mode = "utterances"
            json.dump({"model": model_name, "mode": mode, "file": os.path.basename(mp3), "duration": round(dur, 1), "segments": data},
                      open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            print("[%s] %s  %.0fs audio -> %d segs in %.0fs" % (key, name, dur, len(data), time.time() - t), flush=True)


if __name__ == "__main__":
    main()
