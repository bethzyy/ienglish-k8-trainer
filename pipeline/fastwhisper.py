# -*- coding: utf-8 -*-
"""faster-whisper 加载补丁：本机 CPU（i7-1265U，实测约 2.3GHz）上 small.en 编码 30 秒窗口要 6.5 秒，
而 faster-whisper 不论音频多短都把特征补齐到 3000 帧 —— 一句 5 秒的回答也要等 6 秒。
这里把特征只补到“实际时长向上取整到 3 秒”，短录音提速 5 倍，长录音省 15~30%。"""
import math
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.feature_extractor import FeatureExtractor

_orig_call = FeatureExtractor.__call__


def _patched_call(self, audio, chunk_length=None):
    f = _orig_call(self, audio, chunk_length)
    try:
        frames = int(audio.shape[-1] / 160) + 1
        need = min(f.shape[-1], int(math.ceil(frames / 300.0)) * 300)
        if need < f.shape[-1]:
            f = np.ascontiguousarray(f[..., :need])
    except Exception:
        pass
    return f


FeatureExtractor.__call__ = _patched_call

# transcribe() 内部还会对每段特征 pad_or_trim 到 3000 帧（transcribe.py 第 1180/1820 行），所以这里也要改：
# 只补到 300 帧的整数倍（ctranslate2 接受 ≤3000 的任意长度）。
import faster_whisper.transcribe as _T

_orig_pad_or_trim = _T.pad_or_trim


def _pad300(array, *args, **kwargs):
    a = np.asarray(array)
    if a.ndim < 2 or a.shape[-1] > 3000 or (args and args[0] != 3000):
        return _orig_pad_or_trim(array, *args, **kwargs)
    n = a.shape[-1]
    need = int(math.ceil(n / 300.0)) * 300
    if need > n:
        pad = [(0, 0)] * a.ndim
        pad[-1] = (0, need - n)
        a = np.pad(a, pad)
    return a


_T.pad_or_trim = _pad300


def load_model(name="small.en", cpu_threads=4):
    """加载模型；small.en 不可用时退回 base.en。
    实测本机（i7-1265U，约 2.3GHz）：4 线程综合最快 —— ctranslate2 在 CPU 上小 batch 的瓶颈是每个算子的线程同步开销，线程越多越慢。"""
    try:
        return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=cpu_threads)
    except Exception as e:
        print("[asr] model %s unavailable (%s), fallback base.en" % (name, str(e)[:80]), flush=True)
        return WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=cpu_threads)
