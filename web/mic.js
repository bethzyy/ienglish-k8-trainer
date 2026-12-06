/* 麦克风语音输入（AI 学习助手 chat.html 和 查一查 lookup.html 共用）。纯 ES5，WebView 56 能跑。
   用法（两处一样）：
     K8Mic.start({ auto: true })            → Promise；开始听，auto = 自动检测说完（静音 1.1 s 停，7 s 没声音停，最长 30 s）
     K8Mic.onEnd = fn; K8Mic.onTick = fn;   → 自动结束时调 onEnd；每帧调 onTick(rms, 秒)
     K8Mic.finishAuto()                      → 立刻结束（相当于"再说一下麦克风就停"）
     K8Mic.stop()                            → Promise<{blob, dur} | {silent:true} | null>，blob 是 16k 单声道 wav
     K8Mic.transcribe(blob, cb)              → 在线识别（qwen3-asr，中英文都行），cb(text)，失败 cb('')
     K8Mic.beep(880, 0.12)                   → 提示音
   注意：devtools 里 element.click() 不算用户手势，AudioContext 恢复不了 → 立刻报"没准备好"；真机上手指点没问题。 */
window.K8Mic = {
  ctx: null, stream: null, src: null, node: null, chunks: [], on: false, t0: 0, inRate: 48000, rms: 0,
  vad: null, timer: null, endSilence: 1100, autoEnd: false, needFresh: false, onTick: null, onEnd: null, token: 0,
  start: function (opt) {
    var self = this, tk = ++this.token;
    opt = opt || {};
    return new Promise(function (resolve, reject) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { reject(new Error('这个页面用不了麦克风')); return; }
      navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
        if (tk !== self.token) { try { stream.getTracks().forEach(function (x) { x.stop(); }); } catch (e) {} reject({ stale: true }); return; }   // 已经被新的一次 start/stop 取代
        self.stream = stream;
        if (self.needFresh && self.ctx) { try { self.ctx.close(); } catch (e) {} self.ctx = null; }
        self.needFresh = false;
        if (!self.ctx) { try { self.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) {} }
        var ctx = self.ctx;
        if (!ctx) { self.release(); reject(new Error('浏览器不支持录音')); return; }
        var setup = function () {
          if (ctx.state !== 'running') { self.release(); var err = new Error('请点一下按钮再说话'); err.noaudio = true; reject(err); return; }
          if (self.timer) { clearTimeout(self.timer); self.timer = null; }
          self.inRate = ctx.sampleRate;
          self.src = ctx.createMediaStreamSource(stream);
          var node = ctx.createScriptProcessor(4096, 1, 1), mute = ctx.createGain();
          mute.gain.value = 0;   // 不监听自己的声音（连到 destination 只是为了让音频节点保持工作）
          self.node = node; self.chunks = []; self.rms = 0;
          self.autoEnd = !!opt.auto;
          self.vad = { noise: 0, n: 0, heard: false, loud: 0, lastLoud: 0, first: -1, start: Date.now(), peak: 0 };
          node.onaudioprocess = function (ev) {
            var d = ev.inputBuffer.getChannelData(0), sum = 0, i, copy = new Float32Array(d.length);
            for (i = 0; i < d.length; i++) { sum += d[i] * d[i]; copy[i] = d[i]; }
            var rms = Math.sqrt(sum / d.length), v = self.vad, now = Date.now(), idx = self.chunks.length;
            self.chunks.push(copy);
            self.rms = self.rms * 0.6 + rms * 0.4;
            var tt = idx * 4096 / self.inRate;   // 开录后第几秒
            if (v) {
              if (tt >= 0.3) {                   // 前 0.3 s 是"叮"的提示音，不算
                if (rms > v.peak) v.peak = rms;
                if (tt < 0.9 && rms < 0.03 && !v.heard) { v.n++; v.noise = v.n > 1 ? Math.min(v.noise, rms) : rms; }   // 噪声底：取最安静的一帧
                var thr = Math.max(0.012, v.noise * 3.5);
                if (rms > thr) { v.loud++; v.lastLoud = now; } else v.loud = 0;
                if (!v.heard && v.loud >= 3) { v.heard = true; v.first = Math.max(0, idx - 5); }
              }
              if (self.autoEnd) {
                if (v.heard && now - v.lastLoud > self.endSilence) self.finishAuto();
                else if (!v.heard && now - v.start > 7000) self.finishAuto();
              }
            }
            if (self.onTick) self.onTick(self.rms, (now - self.t0) / 1000);
          };
          self.src.connect(node); node.connect(mute); mute.connect(ctx.destination);
          self.on = true; self.t0 = Date.now();
          var maxSec = opt.maxSec || (self.autoEnd ? 30 : 60);
          self.timer = setTimeout(function () { if (!self.on) return; if (self.autoEnd) self.finishAuto(); else if (opt.onMax) opt.onMax(); }, maxSec * 1000);
          resolve('started');
        };
        if (ctx.state === 'running') { setup(); return; }
        ctx.resume().then(setup, function () { setup(); });
      }).catch(function (e) { reject(new Error(e && (e.name === 'NotAllowedError' || e.name === 'PermissionDeniedError') ? '麦克风权限被拒绝' : ((e && e.message) || '麦克风打不开'))); });
    });
  },
  finishAuto: function () { if (this.on && this.onEnd) { var f = this.onEnd; this.onEnd = null; f(); } },
  release: function () {
    if (this.stream) { try { this.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {} }
    this.stream = null; this.on = false;
  },
  stop: function () {
    var self = this;
    self.token++;
    return new Promise(function (resolve) {
      if (self.timer) { clearTimeout(self.timer); self.timer = null; }
      if (!self.on) { self.release(); resolve(null); return; }
      self.on = false;
      try { self.node.disconnect(); } catch (e) {}
      try { self.src.disconnect(); } catch (e) {}
      self.release();
      self.node = null; self.src = null;
      var v = self.vad, chunks = self.chunks, from = 0, i;
      self.vad = null; self.chunks = [];
      var heard = !!(v && (v.heard || v.peak > Math.max(0.006, v.noise * 2.5)));
      if (!heard) { self.needFresh = true; resolve({ silent: true }); return; }
      if (v && v.heard) from = Math.min(from = v.first, chunks.length - 1);
      var total = 0;
      for (i = from; i < chunks.length; i++) total += chunks[i].length;
      var pcm = new Float32Array(total), pos = 0;
      for (i = from; i < chunks.length; i++) { pcm.set(chunks[i], pos); pos += chunks[i].length; }
      var blob = self.wavBlob(self.to16k(pcm, self.inRate));
      resolve({ blob: blob, dur: Math.max(0, (blob.size - 44) / 32000) });
    });
  },
  to16k: function (f32, rate) {
    if (rate === 16000) return f32;
    var n = Math.floor(f32.length * 16000 / rate), out = new Float32Array(n);
    for (var i = 0; i < n; i++) { var p = i * rate / 16000, i0 = Math.floor(p), fr = p - i0; out[i] = f32[i0] * (1 - fr) + (f32[i0 + 1] || 0) * fr; }
    return out;
  },
  wavBlob: function (f32) {
    var n = f32.length, buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    function str(o, s) { for (var i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); }
    str(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); str(8, 'WAVE'); str(12, 'fmt ');
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 16000, true);
    v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, 'data'); v.setUint32(40, n * 2, true);
    for (var i = 0; i < n; i++) { var s = Math.max(-1, Math.min(1, f32[i])); v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true); }
    return new Blob([buf], { type: 'audio/wav' });
  },
  /** 在线识别。实测 qwen3-asr 不挑 lang：英文单词、中文成语在哪种模式下都认得对，所以统一走 lang=zh */
  transcribe: function (blob, cb) {
    var xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/transcribe?lang=zh', true);
    xhr.onload = function () {
      var j = null;
      try { j = JSON.parse(xhr.responseText); } catch (e) {}
      cb(j && !j.error ? String(j.text || '').trim() : '');
    };
    xhr.onerror = function () { cb(''); };
    xhr.send(blob);
  },
  beep: function (freq, dur) {
    var ctx = this.ctx;
    if (!ctx) { try { ctx = this.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; } }
    try {
      if (ctx.state !== 'running') ctx.resume();
      var o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime;
      o.frequency.value = freq;
      o.connect(g); g.connect(ctx.destination);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.1, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.start(t); o.stop(t + dur + 0.02);
    } catch (e) {}
  }
};
