/* 中考听说训练机 v2 — 前端（兼容 Android WebView 56：无 ?. ?? flat padStart，无尾随逗号参数，无对象展开） */
(function () {
'use strict';

var $ = function (s, el) { return (el || document).querySelector(s); };
var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
var view = $('#view'), bottom = $('#bottom'), title = $('#title'), btnBack = $('#btnBack');
var recBox = $('#recorder'), recBtn = $('#btnRec'), recHint = $('#recHint'), recTime = $('#recTime'), vuFill = $('#vuFill');
var TYPE_NAME = { choice: '听后选择', qa: '听后回答', retell: '听后转述', read: '短文朗读', gkrecord: '听后记录', gkretell: '听后转述', gkqa: '回答问题' };
var VIEW_TITLE = { exam: '中考模拟考', examResult: '模拟考成绩单', papers: '中考真题研习', wrong: '错题本', report: '学习报告', gk: '高考题型说明', gkExam: '高考模拟考', gkRecord: '高考听后记录', gkqa: '高考回答问题' };

function pad(n) { return (n < 10 ? '0' : '') + n; }
function fmtTime(sec) { sec = Math.max(0, Math.floor(sec)); return pad(Math.floor(sec / 60)) + ':' + pad(sec % 60); }
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
function srcHTML(s) { return s ? '<div class="hint mt">来源：' + esc(s) + '</div>' : ''; } // 材料署名（真题 / VOA / AI 原创）
function bandOf(r) { return r >= 0.9 ? '优秀' : r >= 0.72 ? '良好' : r >= 0.5 ? '合格' : '待加强'; }
function today() { var d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
function fmtDate(sec) { if (!sec) return ''; var d = new Date(sec * 1000); return d.getMonth() + 1 + '月' + d.getDate() + '日 ' + pad(d.getHours()) + ':' + pad(d.getMinutes()); }
function barColor(p) { return p >= 80 ? '#22a06b' : p >= 60 ? '#f08c00' : '#e5484d'; }

/* ---------------- API ---------------- */
function api(method, path, body) {
  var opt = { method: method, headers: {} };
  if (body !== undefined) {
    if (body instanceof Blob) { opt.body = body; }
    else { opt.body = JSON.stringify(body); opt.headers['Content-Type'] = 'application/json'; }
  }
  return fetch(path, opt).then(function (r) {
    return r.text().then(function (t) {
      var j; try { j = JSON.parse(t); } catch (e) { throw new Error('返回格式错误：' + t.slice(0, 80)); }
      if (r.status >= 500) throw new Error(j.error || '服务器错误');
      return j;
    });
  });
}
function offline(e) {
  console.error(e);
  return '<div class="offline">连不上训练机服务。<br><span class="small">训练机内置服务没响应，点重试；还不行就重启学习机。(' + esc(e.message || e) + ')</span></div>' +
    '<div class="center mt"><button class="btn" onclick="location.reload()">重试</button></div>';
}

/* ---------------- 播放器 ---------------- */
/* 播放也走 Web Audio（和录音共用一个 AudioContext；<audio> 只做兜底）。解码后降成 16k 单声道缓存，省内存。
   注：曾怀疑 <audio> 播放会让录音失效，后来证实模拟考录音 0 秒是限时回调里二次 stop 的 bug，与此无关。 */
var audioEl = null, bufCache = {};
function getCtx() { if (!Rec.ctx) { try { Rec.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) {} } return Rec.ctx; }
/* 在用户点击的回调里调用：把音频上下文建好/唤醒（系统要求音频由用户手势触发） */
function primeAudio() { var c = getCtx(); if (c && c.state === 'suspended') c.resume(); }
function stopAudio() {
  if (audioEl) { try { audioEl.pause(); } catch (e) {} audioEl = null; }
  if (Rec.cur) { try { Rec.cur.onended = null; Rec.cur.stop(); } catch (e) {} Rec.cur = null; }
  if (Rec.playTimer) { clearTimeout(Rec.playTimer); Rec.playTimer = null; }
}
/* 播放 src times 遍，遍间隔 gapSec 秒；onTick(已播遍数, 总遍数)；onDone()。返回停止函数 */
function playAudio(src, times, gapSec, onTick, onDone) {
  stopAudio();
  times = times || 1; gapSec = gapSec == null ? 1.5 : gapSec;
  // 音频 URL 带内容版本号：重新切过的音频文件名不变，学习机的缓存（一天）会放旧录音 → 和题目对不上
  if (src.indexOf('/audio/') === 0 && src.indexOf('?') < 0 && window.AUDIO_VER) src += '?v=' + window.AUDIO_VER;
  var ctx = getCtx(), played = 0, alive = true;
  var done = function () { if (alive) { alive = false; onDone(); } };
  var tick = function (n) { if (onTick) onTick(n, times); };
  if (!ctx || !ctx.decodeAudioData || !window.XMLHttpRequest) return playAudioEl(src, times, gapSec, onTick, onDone);
  primeAudio();
  if (onTick) onTick(0, times);
  var playBuf = function (buf) {
    if (!alive) return;
    var s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.destination); Rec.cur = s;
    s.onended = function () {
      if (!alive) return;
      played++; tick(played);
      if (played >= times) { Rec.cur = null; done(); return; }
      Rec.playTimer = setTimeout(function () { Rec.playTimer = null; playBuf(buf); }, gapSec * 1000);
    };
    s.start();
  };
  if (bufCache[src]) { playBuf(bufCache[src]); }
  else {
    var xhr = new XMLHttpRequest(); xhr.open('GET', src, true); xhr.responseType = 'arraybuffer';
    xhr.onload = function () {
      if (!alive) return;
      ctx.decodeAudioData(xhr.response, function (ab) {
        if (!alive) return;
        try {
          var ch = ab.getChannelData(0), ratio = ab.sampleRate / 16000, n = Math.floor(ch.length / ratio), out = new Float32Array(n);
          for (var i = 0; i < n; i++) { var p = i * ratio, i0 = Math.floor(p), f = p - i0, i1 = Math.min(ch.length - 1, i0 + 1); out[i] = ch[i0] * (1 - f) + ch[i1] * f; }
          var buf = ctx.createBuffer(1, n, 16000); buf.copyToChannel(out, 0);
          if (Object.keys(bufCache).length > 12) bufCache = {};
          bufCache[src] = buf; playBuf(buf);
        } catch (e) { playAudioEl(src, times, gapSec, onTick, onDone); }
      }, function () { playAudioEl(src, times, gapSec, onTick, onDone); });
    };
    xhr.onerror = function () { playAudioEl(src, times, gapSec, onTick, onDone); };
    xhr.send();
  }
  return function () { alive = false; stopAudio(); };
}
/* 兜底：<audio> 元素播放 */
function playAudioEl(src, times, gapSec, onTick, onDone) {
  var el = new Audio(); audioEl = el; el.src = src; var played = 0, stopped = false;
  if (onTick) onTick(0, times);
  el.onended = function () {
    if (stopped) return;
    played++;
    if (onTick) onTick(played, times);
    if (played >= times) { onDone(); return; }
    setTimeout(function () { if (!stopped) { el.currentTime = 0; el.play().catch(function () { onDone(); }); } }, gapSec * 1000);
  };
  el.onerror = function () { if (!stopped) onDone(); };
  el.play().catch(function () { onDone(); });
  return function () { stopped = true; el.pause(); if (audioEl === el) audioEl = null; };
}

/* ---------------- 录音机（WebView 56 无 MediaRecorder，用 ScriptProcessor 采 16k WAV） ---------------- */
var Rec = {
  ctx: null, stream: null, node: null, src: null, chunks: [], on: false, t0: 0, timer: null, maxSec: 0, inRate: 48000, rmsAvg: 0, onAuto: null,
  start: function (opts) {
    var self = this; opts = opts || {};
    return new Promise(function (resolve, reject) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { reject(new Error('这个页面不能用麦克风')); return; }
      navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
        self.stream = stream;
        // 上一次没录到声音：换一个全新的音频上下文（在用户点击的回调里重建，系统才认）
        var fresh = opts.fresh || self.needFresh; self.needFresh = false;
        if (fresh && self.ctx) { try { self.ctx.close(); } catch (e) {} self.ctx = null; }
        var ctx = getCtx();
        var setup = function () {
          // 没有用户手势时（定时器自动开始录音），WebView 可能不让音频上下文运行，这时录出来的全是空的 —— 必须让用户点按钮
          if (ctx.state !== 'running') {
            try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
            self.stream = null;
            var err = new Error('点一下按钮开始录音'); err.noaudio = true; reject(err); return;
          }
          self.inRate = ctx.sampleRate;
          self.src = ctx.createMediaStreamSource(stream);
          var node = ctx.createScriptProcessor(4096, 1, 1);
          self.node = node; self.chunks = []; self.rmsAvg = 0;
          node.onaudioprocess = function (ev) {
            var d = ev.inputBuffer.getChannelData(0), sum = 0, i, copy = new Float32Array(d.length);
            for (i = 0; i < d.length; i++) { sum += d[i] * d[i]; copy[i] = d[i]; }
            var rms = Math.sqrt(sum / d.length);
            self.rmsAvg = self.rmsAvg * 0.6 + rms * 0.4;
            self.chunks.push(copy);
          };
          self.src.connect(node); node.connect(ctx.destination);
          self.on = true; self.t0 = Date.now(); self.maxSec = opts.maxSec || 0; self.onAuto = opts.onAuto || null;
          recBtn.textContent = '■ ' + (opts.stopText || '说完点这里结束'); recBtn.classList.add('on');
          recTime.textContent = '00:00';
          self.timer = setInterval(function () {
            var sec = (Date.now() - self.t0) / 1000;
            recTime.textContent = fmtTime(sec);
            vuFill.style.width = Math.min(100, Math.round(self.rmsAvg * 500)) + '%';
            if (self.maxSec && sec >= self.maxSec && self.on) { beep(1); self.stop().then(function (b) { if (self.onAuto) self.onAuto(b, sec); }); }
          }, 150);
          resolve('started');
        };
        if (ctx.state === 'running' && !opts.recover) { setup(); return; }
        // 重试时先 suspend 再 resume，把音频线程重新拉起来（第一次录到空白的情况）
        (ctx.state === 'running' ? ctx.suspend().then(function () { return ctx.resume(); }) : ctx.resume()).then(setup, function () { setup(); });
      }).catch(function (e) { reject(new Error(e.name === 'NotAllowedError' || e.name === 'PermissionDeniedError' ? '麦克风权限被拒绝' : (e.message || e.name))); });
    });
  },
  stop: function () {
    var self = this;
    return new Promise(function (resolve) {
      if (!self.on) { resolve(null); return; }
      self.on = false; clearInterval(self.timer); self.timer = null;
      try { self.node.disconnect(); } catch (e) {}
      try { self.src.disconnect(); } catch (e) {}
      try { self.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
      self.node = null; self.stream = null; self.src = null;
      recBtn.textContent = '🎙 开始录音'; recBtn.classList.remove('on'); vuFill.style.width = '0%';
      var dur = (Date.now() - self.t0) / 1000;
      resolve(self.wavBlob(self.chunks, dur));
    });
  },
  /* 线性重采样到 16k，返回 Int16 */
  to16k: function (arr) {
    var ratio = this.inRate / 16000, n = Math.floor(arr.length / ratio), out = new Int16Array(n), i;
    for (i = 0; i < n; i++) {
      var p = i * ratio, i0 = Math.floor(p), i1 = Math.min(arr.length - 1, i0 + 1), f = p - i0;
      var s = arr[i0] * (1 - f) + arr[i1] * f; s = Math.max(-1, Math.min(1, s));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  },
  wavBlob: function (chunks, dur) {
    var parts = chunks.map(this.to16k, this), n = parts.reduce(function (a, c) { return a + c.length; }, 0);
    var buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf), o = 44;
    function ws(off, s) { for (var i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)); }
    ws(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); ws(8, 'WAVE'); ws(12, 'fmt ');
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 16000, true);
    v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); ws(36, 'data'); v.setUint32(40, n * 2, true);
    parts.forEach(function (c) { for (var i = 0; i < c.length; i++) { v.setInt16(o, c[i], true); o += 2; } });
    var b = new Blob([buf], { type: 'audio/wav' }); b.duration = dur; return b;
  }
};
function blobDur(blob) { return blob ? (blob.size - 44) / 32000 : 0; }
/* 录音启动失败：给一个按钮让用户点（用户手势），而不是干等 */
function recError(e, retry) {
  recBox.classList.add('hide'); Rec.needFresh = true;
  bottom.innerHTML = '<div class="card offline">' + (e && e.noaudio ? '系统要求点一下按钮才能开始录音' : '无法使用麦克风：' + esc((e && e.message) || e)) + '</div><button class="btn big green" id="recred">▶ 点此开始录音</button>';
  var b = $('#recred'); if (b) b.onclick = retry;
}
/* 录音太短：重新录；模拟考里 3 次都没录到就记 0 分继续。返回提示文字 */
function shortRec(opt, dur, retry, skip) {
  opt.fails = (opt.fails || 0) + 1; Rec.needFresh = true;
  if (opt.mode === 'exam' && opt.fails >= 3 && skip) { skip(); return ''; }
  bottom.innerHTML = '<div class="btn-row"><button class="btn green" id="again">▶ 重新录音</button>' +
    (opt.mode === 'exam' && skip ? '<button class="btn secondary" id="skip">跳过本题（记 0 分）</button>' : '<button class="btn secondary" id="back2">返回</button>') + '</div>';
  $('#again').onclick = retry;
  var s = $('#skip'); if (s) s.onclick = skip;
  var bk = $('#back2'); if (bk) bk.onclick = back;
  return '没有录到声音（' + dur.toFixed(1) + ' 秒），请靠近麦克风再说一次。';
}

/* 提示音（用振荡器，不依赖音频文件） */
function beep(times) {
  try {
    var ctx = getCtx(); times = times || 1;
    for (var k = 0; k < times; k++) {
      var o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.value = 880; o.connect(g); g.connect(ctx.destination);
      var t = ctx.currentTime + k * 0.35;
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.25, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.25);
      o.start(t); o.stop(t + 0.3);
    }
  } catch (e) {}
}
function countdown(sec, onTick, onDone) {
  var left = sec, t = setInterval(function () { left--; onTick(left); if (left <= 0) { clearInterval(t); onDone(); } }, 1000);
  onTick(left);
  return function () { clearInterval(t); };
}
function timerBox(sel, label, left, warnAt) { var el = $(sel); if (!el) return; el.textContent = label + fmtTime(left); el.classList.toggle('warn', left <= warnAt); }

/* 录音 → 识别 → 评分 */
function recognize(blob) {
  return api('POST', '/api/transcribe', blob);
}
function grade(body) { return api('POST', '/api/grade', body); }

/* ---------------- 路由 ---------------- */
var NAV = [];
function show(name, param, noPush) {
  stopAudio(); Rec.stop(); primeAudio();
  if (!noPush) NAV.push({ name: name, param: param });
  recBox.classList.add('hide'); recBtn.disabled = false; bottom.innerHTML = ''; view.innerHTML = '';
  btnBack.classList.toggle('hide', NAV.length <= 1);
  title.textContent = name === 'home' ? (getStage() === 'gk' ? '高考听说训练机' : '中考听说训练机') : (TYPE_NAME[name] || VIEW_TITLE[name] || '');
  view.innerHTML = '<div class="card center">加载中…</div>';
  try { Views[name](param); } catch (e) { view.innerHTML = offline(e); }
}
function back() { if (NAV.length > 1) { NAV.pop(); var cur = NAV[NAV.length - 1]; show(cur.name, cur.param, true); } else home(); }
function home() { NAV = []; show('home'); }
btnBack.onclick = back;
setInterval(function () { var d = new Date(); $('#clock').textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()); }, 10000);
// 支持深链接：#choice / #qa / #retell / #read / #exam / #papers / #wrong / #report / #item/qa/bj2013_qa5（调试和错题直达用）
window.addEventListener('load', function () {
  var h = (location.hash || '').replace(/^#/, '').split('/');
  if (h[0] && Views[h[0]]) { NAV = [{ name: 'home', param: null }]; show(h[0], null, true); }
  else if (h[0] === 'paper' && h[1]) { NAV = [{ name: 'home', param: null }, { name: 'papers', param: null }]; show('papers', h[1], true); }
  else if (h[0] === 'result' && h[1]) { NAV = [{ name: 'home', param: null }]; show('examResult', h[1], true); }
  else if (h[0] === 'item' && h[1] && h[2]) { NAV = [{ name: 'home', param: null }]; practiceItem({ type: h[1], item_id: h[2] }); }
  else show('home');
});

var Views = {};

/* ---------------- 首页：按学段分专区（中考 / 高考），通用的东西放最下面 ---------------- */
/* 学段切换记在 localStorage 里；中考专区只放中考的东西，高考专区只放高考的东西，不再混在一起 */
var STAGES = [
  { id: 'zk', name: '中考', who: '初三', sub: '北京中考英语听说机考 · 满分 40 分 · 约 30 分钟' },
  { id: 'gk', name: '高考', who: '高中', sub: '北京高考英语听说机考 · 满分 50 分 · 约 35 分钟' }
];
function getStage() { var s = 'zk'; try { s = localStorage.getItem('k8_stage') || 'zk'; } catch (e) {} return s === 'gk' ? 'gk' : 'zk'; }
function setStage(s) { try { localStorage.setItem('k8_stage', s === 'gk' ? 'gk' : 'zk'); } catch (e) {} home(); }
function recentCard(bt, keys) {
  return '<div class="card"><h2>最近表现</h2><div class="grid">' + keys.map(function (k) {
    var v = bt[k] || { count: 0, avg: 0, recent: [] };
    return '<div style="flex:1 1 40%;min-width:150px"><div><b>' + TYPE_NAME[k] + '</b> <span class="small muted">' + (v.count ? '均 ' + v.avg + '%' : '还没练') + '</span></div><div class="bars">' +
      v.recent.map(function (p) { return '<div style="height:' + Math.max(4, p) + '%;background:' + barColor(p) + '"></div>'; }).join('') + '</div></div>';
  }).join('') + '</div></div>';
}
Views.home = function () {
  api('GET', '/api/home').then(function (s) {
    var bt = s.by_type, t = s.today, st = getStage(), isGk = st === 'gk', it = s.items;
    if (s.ver) { if (window.AUDIO_VER && window.AUDIO_VER !== s.ver) bufCache = {}; window.AUDIO_VER = s.ver; }
    var seg = '<div class="seg">' + STAGES.map(function (x) {
      return '<div class="seg-item' + (x.id === st ? ' on' : '') + '" onclick="setStage(\'' + x.id + '\')"><div class="seg-name">' + x.name + '<span class="seg-who">' + x.who + '</span></div><div class="seg-sub">' + x.sub + '</div></div>';
    }).join('') + '</div>';
    var zone;
    if (isGk) {
      zone = '<div class="zone"><div class="zone-h">🎓 高考专区 <span class="muted small">高中 · 北京卷</span></div><div class="grid">' +
        '<div class="tile" onclick="show(\'gkRecord\')"><div class="ico">📋</div><div class="name">听后记录</div><div class="sub">6 分 · 填表 4 空' + (it.gkrecord ? ' · ' + it.gkrecord + ' 篇' : '') + '</div></div>' +
        '<div class="tile" onclick="show(\'gkqa\')"><div class="ico">💬</div><div class="name">回答问题</div><div class="sub">6 分 · 读短文答 3 问' + (it.gkqa ? ' · ' + Math.round(it.gkqa / 3) + ' 篇' : '') + '</div></div>' +
        '<div class="tile wide" onclick="show(\'gkExam\')"><div class="ico">📝</div><div class="name">高考模拟考</div><div class="sub">听后选择 · 听后记录 · 转述 · 朗读 · 回答问题 · 按官方流程约 35 分钟</div></div>' +
        '</div><div class="hint" style="padding:0 8px">听后选择、听后转述、短文朗读在模拟考里按官方流程练。<a href="#gk" onclick="show(\'gk\');return false">题型与分值说明</a></div></div>';
    } else {
      zone = '<div class="zone"><div class="zone-h">🎯 中考专区 <span class="muted small">初三 · 北京卷</span></div><div class="grid">' +
        '<div class="tile" onclick="show(\'choice\')"><div class="ico">🎧</div><div class="name">听后选择</div><div class="sub">9 分 · ' + it.choice + ' 题</div></div>' +
        '<div class="tile" onclick="show(\'qa\')"><div class="ico">💬</div><div class="name">听后回答</div><div class="sub">12 分 · ' + it.qa + ' 题</div></div>' +
        '<div class="tile" onclick="show(\'retell\')"><div class="ico">🎯</div><div class="name">听后转述</div><div class="sub">10 分 · 看导图转述 · ' + it.retell + ' 篇</div></div>' +
        '<div class="tile" onclick="show(\'read\')"><div class="ico">📖</div><div class="name">短文朗读</div><div class="sub">9 分 · 约 100 词 · ' + it.read + ' 篇</div></div>' +
        '<div class="tile wide" onclick="show(\'exam\')"><div class="ico">📝</div><div class="name">中考模拟考</div><div class="sub">按官方流程 · 约 30 分钟 · 40 分 · 不可回改</div></div>' +
        '<div class="tile wide" onclick="show(\'papers\')"><div class="ico">📚</div><div class="name">中考真题研习</div><div class="sub">2025–2026 年考生回忆版 · 按题型拆开练</div></div>' +
        '</div></div>';
    }
    var common = '<div class="zone"><div class="zone-h">通用 <span class="muted small">不分学段</span></div><div class="grid">' +
      '<div class="tile" onclick="show(\'wrong\')"><div class="ico">❌</div><div class="name">错题本</div><div class="sub">' + s.wrong_open + ' 道</div></div>' +
      '<div class="tile" onclick="show(\'report\')"><div class="ico">📊</div><div class="name">学习报告</div><div class="sub">趋势与弱项</div></div>' +
      '<div class="tile wide" onclick="location.href=\'/chat.html\'"><div class="ico">🤖</div><div class="name">AI 学习助手</div><div class="sub">打字或说话提问 · 各科都能问 · 能画图</div></div>' +
      '<div class="tile" onclick="location.href=\'/lookup.html\'"><div class="ico">🔍</div><div class="name">查一查</div><div class="sub">英语单词 · 语文词语 · 学科知识</div></div>' +
      '<div class="tile" onclick="location.href=\'https://map.baidu.com/\'"><div class="ico">📍</div><div class="name">百度地图</div><div class="sub">查地点 · 看路线</div></div>' +
      '</div></div>';
    view.innerHTML =
      '<div class="card"><div class="metrics">📅 ' + esc(today()) + ' · 今天练了 <b>' + t.count + '</b> 次 · 连续 <b>' + s.streak + '</b> 天 · 错题本 <b>' + s.wrong_open + '</b> 道</div></div>' +
      seg + zone + common +
      recentCard(bt, isGk ? ['gkrecord', 'gkqa'] : ['choice', 'qa', 'retell', 'read']) + settingsCard();
  }).catch(function (e) { view.innerHTML = offline(e); });
};

/* 设置卡片：亮度滑块（只在学习机里有 K8 接口时显示）+ 回 iEnglish 原系统的按钮 */
function settingsCard() {
  var h = '<div class="card"><h2>设置</h2>';
  if (window.K8 && K8.getBrightness) {
    var bv = 120;
    try { bv = K8.getBrightness(); } catch (e) {}
    h += '<div class="brow"><span class="blabel">🔆 亮度</span><input type="range" id="bright" min="10" max="255" step="5" value="' + bv + '"' +
      ' oninput="document.getElementById(\'brightV\').textContent = this.value" onchange="brightSet(this.value)"><b id="brightV">' + bv + '</b></div>' +
      '<div class="hint">往左调暗、往右调亮，调好会一直记着。</div>';
  }
  h += '<div class="btn-row"><button class="btn secondary" onclick="openIenglish()">打开 iEnglish 原系统</button></div>' +
    '<div class="hint">开机直接进这里（训练机就是桌面）。要用原来的 iEnglish 系统，点上面的按钮。回来：在登录页按一下返回键（◁）；登录进去了就按住返回键 1 秒。</div></div>';
  return h;
}
function openIenglish() {
  if (window.K8 && K8.openApp) K8.openApp('ienglish');
}
function brightSet(v) {
  v = parseInt(v, 10);
  if (!(v >= 10 && v <= 255)) v = 120;
  if (window.K8 && K8.setBrightness) K8.setBrightness(v);
}

/* ---------------- 听后选择（一组 = 一段材料 + 1~2 题） ---------------- */
function groupChoices(items) {
  var groups = [], byKey = {};
  items.forEach(function (it) {
    var k = it.group || it.id;
    if (!byKey[k]) { byKey[k] = { audio: it.audio, text: it.text, topic: it.topic, source: it.source, qs: [] }; groups.push(byKey[k]); }
    byKey[k].qs.push(it);
  });
  return groups;
}
Views.choice = function () {
  api('GET', '/api/items?type=choice&count=6').then(function (items) {
    if (!items.length) { view.innerHTML = '<div class="card">题库里还没有听后选择题。</div>'; return; }
    runChoice(groupChoices(items), 0, { mode: 'practice' });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function runChoice(groups, gi, opt) {
  opt = opt || {}; opt.right = opt.right || 0;
  var g = groups[gi], answered = 0, stop = null;
  view.innerHTML = '<div class="card"><div class="hint">第 ' + (gi + 1) + ' / ' + groups.length + ' 段材料' + (opt.mode === 'exam' ? ' · 模拟考' : ' · 已答对 ' + opt.right + ' 题') + '</div>' +
    '<div class="player mt"><button class="btn" id="play">▶ 播放录音（两遍）</button><span class="playstate" id="ps"></span></div></div>' +
    g.qs.map(function (q, k) {
      return '<div class="card" id="q' + k + '"><h2>' + (g.qs.length > 1 ? (k + 1) + '. ' : '') + esc(q.question) + '</h2>' +
        q.options.map(function (o, j) { return '<button class="opt" data-q="' + k + '" data-k="' + j + '">' + 'ABC'[j] + '. ' + esc(o) + '</button>'; }).join('') +
        '<div class="fb"></div></div>';
    }).join('') +
    '<div class="card hint' + (opt.mode === 'exam' ? ' hide' : '') + '" id="txtc">原文（答完显示）：<div id="txt" class="ansi"></div>' + srcHTML(g.source) + '</div>';
  function play() {
    if (stop) stop();
    if (opt.mode === 'exam') $('#play').disabled = true;
    $('#ps').textContent = '播放中…';
    stop = playAudio('/audio/' + g.audio, 2, 1.5, function (a, b) { if (a && a < b) $('#ps').textContent = '第 ' + (a + 1) + ' 遍…'; }, function () { $('#ps').textContent = '播放完毕'; });
  }
  $('#play').onclick = play;
  $$('.opt').forEach(function (b) {
    b.onclick = function () {
      var k = +b.dataset.q, q = g.qs[k];
      if (q.__done) return;
      q.__done = true; q.__sel = +b.dataset.k;
      $$('#q' + k + ' .opt').forEach(function (x) { x.classList.remove('sel'); }); b.classList.add('sel');
      grade({ type: 'choice', item_id: q.id, answer: 'ABC'[q.__sel], mode: opt.mode || 'practice', exam_id: opt.examId }).then(function (r) {
        if (r.correct) opt.right++;
        if (opt.mode !== 'exam') { // 模拟考不即时反馈，成绩在考后成绩单里看
          var right = 'ABC'.indexOf((r.answer || 'A').charAt(0));
          $$('#q' + k + ' .opt').forEach(function (x, j) { if (j === right) x.classList.add('right'); else if (j === q.__sel && !r.correct) x.classList.add('wrong'); });
          $('#q' + k + ' .fb').innerHTML = '<div class="mt"><span class="band ' + (r.correct ? '优秀' : '待加强') + '">' + (r.correct ? '答对了 +1.5 分' : '答错了，正确答案 ' + esc(r.answer)) + '</span></div>' +
            (r.explain ? '<div class="metrics">解析：' + esc(r.explain) + '</div>' : '');
          $('#txt').textContent = r.text || '';
        }
        answered++;
        if (answered === g.qs.length) {
          bottom.innerHTML = '<button class="btn big" id="next">' + (gi + 1 < groups.length ? '下一段 →' : (opt.mode === 'exam' ? '进入听后回答 →' : '完成')) + '</button>';
          $('#next').onclick = function () { if (gi + 1 < groups.length) runChoice(groups, gi + 1, opt); else if (opt.onNext) opt.onNext(opt.right); else home(); };
        }
      }).catch(function (e) { $('#q' + k + ' .fb').innerHTML = '<div class="offline">评分失败：' + esc(e.message) + '</div>'; q.__done = false; });
    };
  });
  if (opt.mode === 'exam') setTimeout(play, 1200);
}

/* ---------------- 听后回答 ---------------- */
Views.qa = function () {
  api('GET', '/api/items?type=qa&count=5').then(function (items) {
    if (!items.length) { view.innerHTML = '<div class="card">题库里还没有听后回答題。</div>'; return; }
    runQA(items, 0, { mode: 'practice' });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function runQA(items, i, opt) {
  var it = items[i], stop = null; opt.fails = 0; bottom.innerHTML = '';
  view.innerHTML = '<div class="card"><div class="hint">第 ' + (i + 1) + ' / ' + items.length + ' 题</div>' +
    '<div class="player mt"><button class="btn" id="play">▶ 播放对话（两遍）</button><span class="playstate" id="ps"></span></div></div>' +
    '<div class="card"><h2>' + esc(it.question) + '</h2><div id="timer" class="timer"></div></div>' +
    '<div class="card hint" id="tip">听的时候先想答案；回答时关键信息（谁 / 什么 / 何时 / 何地 / 为什么）要说全。</div>';
  var maxSec = opt.mode === 'exam' ? 10 : 0;
  function afterListen() {
    $('#ps').textContent = opt.mode === 'exam' ? '请口头回答' : '准备好了就回答';
    if (opt.mode === 'exam') setTimeout(startRec, 1200);
    else { bottom.innerHTML = '<button class="btn big green" id="go">开始回答（录音）</button>'; $('#go').onclick = startRec; }
  }
  function play() {
    if (stop) stop();
    if (opt.mode === 'exam') $('#play').disabled = true;
    $('#ps').textContent = '播放中…';
    stop = playAudio('/audio/' + it.audio, 2, 1.5, function (a, b) { if (a && a < b) $('#ps').textContent = '第 ' + (a + 1) + ' 遍…'; }, afterListen);
  }
  $('#play').onclick = play;
  var cancel = null;
  function startRec() {
    bottom.innerHTML = ''; beep(1);
    recBox.classList.remove('hide');
    recHint.textContent = maxSec ? '限时 ' + maxSec + ' 秒，到时自动结束' : '说完再点一次结束';
    if (maxSec) cancel = countdown(maxSec, function (left) { timerBox('#timer', '回答倒计时 ', left, 3); });
    Rec.start({ maxSec: maxSec, recover: opt.fails > 0, onAuto: function (b, sec) { cancel && cancel(); finishRec(b); } }).then(function () {
      recBtn.onclick = function () { finishRec(); };
    }).catch(function (e) { recError(e, startRec); });
    recBtn.onclick = function () { finishRec(); };
  }
  function finishRec(blob) {
    // 到时自动结束时 Rec.start 已经停过并给出了 blob（真机坑：再 stop 一次会得到 null → 被当成"没录到声音"）
    if (cancel) cancel(); recBtn.disabled = true; recHint.textContent = '识别中…（本地引擎，几秒）'; stopAudio();
    (blob ? Promise.resolve(blob) : Rec.stop()).then(function (blob) {
      recBox.classList.add('hide'); recBtn.disabled = false;
      var dur = blobDur(blob);
      if (dur < 0.5) {
        var skip = function () { grade({ type: 'qa', item_id: it.id, transcript: '', words: 0, duration: 0, mode: 'exam', exam_id: opt.examId }).then(function (res) { showQAResult(items, i, opt, res); }).catch(function () { showQAResult(items, i, opt, { unrecognized: true, score: 0, msg: '未作答' }); }); };
        var m = shortRec(opt, dur, startRec, skip); if (m) $('#tip').innerHTML = '<div class="offline">' + m + '</div>';
        return;
      }
      recognize(blob).then(function (r) {
        return grade({ type: 'qa', item_id: it.id, transcript: r.text, words: r.words, duration: dur, mode: opt.mode || 'practice', exam_id: opt.examId });
      }).then(function (res) { showQAResult(items, i, opt, res); })
        .catch(function (e) { $('#tip').innerHTML = '<div class="offline">出错：' + esc(e.message) + '</div>'; bottom.innerHTML = '<button class="btn big" id="again">重试</button>'; $('#again').onclick = function () { opt.doneIdx = -1; runQA(items, i, opt); }; });
    });
  }
  // 模拟考官方结构：同一段对话的第二个问题不再重播，给 4 秒看题后直接接着答
  var second = opt.mode === 'exam' && !!it.group && it.group === opt.doneGroup && opt.doneIdx === i - 1;
  if (opt.mode === 'exam') { if (second) { $('#ps').textContent = '同一段对话的第二问'; setTimeout(startRec, 4000); } else setTimeout(play, 1000); }
}
function showQAResult(items, i, opt, res) {
  $('#timer').textContent = '';
  if (opt.onNext) { // 模拟考：不即时反馈，1 秒后自动下一题
    $('#tip').outerHTML = '<div class="card center" id="result"><div class="metrics">已记录，' + (i + 1 < items.length ? '下一题…' : '进入听后转述…') + '</div></div>';
    setTimeout(function () { opt.doneGroup = items[i].group; opt.doneIdx = i; if (i + 1 < items.length) runQA(items, i + 1, opt); else opt.onNext(items.length); }, 1000);
    return;
  }
  var html;
  if (res.unrecognized) html = '<div class="band 未识别">未识别</div><div class="metrics">' + esc(res.msg) + '</div>';
  else html = '<div class="score-box"><div class="score-big">' + res.score + '<small> / 2</small></div><div class="band ' + res.band + '">' + res.band + '</div></div>' +
    '<div class="metrics">你说的：<span class="ansi">' + esc(res.transcript) + '</span></div>' +
    '<div class="metrics">参考答案：<b>' + res.ref_answers.map(esc).join(' / ') + '</b></div>' +
    (res.issues && res.issues.length ? '<div>注意：' + res.issues.map(function (x) { return '<span class="tag bad">' + esc(x) + '</span>'; }).join('') + '</div>' : '<div class="tag good">关键信息完整</div>') +
    '<div class="metrics small">原文：<span class="ansi">' + esc(items[i].text || '') + '</span></div>' + srcHTML(items[i].source);
  $('#tip').outerHTML = '<div class="card" id="result"><h2>结果</h2>' + html + '</div>';
  $('#result').scrollIntoView();
  bottom.innerHTML = '<div class="btn-row"><button class="btn secondary" id="again">再答一次</button><button class="btn" id="next">' + (i + 1 < items.length ? '下一题 →' : '完成') + '</button></div>';
  $('#again').onclick = function () { runQA(items, i, opt); }; $('#next').onclick = function () { if (i + 1 < items.length) runQA(items, i + 1, opt); else home(); };
}

/* ---------------- 听后转述 ---------------- */
Views.retell = function () {
  api('GET', '/api/items?type=retell&count=1').then(function (items) {
    if (!items.length) { view.innerHTML = '<div class="card">题库里还没有转述题。</div>'; return; }
    runRetell(items[0], { mode: 'practice' });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function mmHTML(mm) {
  var h = '<div class="mindmap"><div class="mm-center">' + esc(mm.center) + '</div>';
  mm.branches.forEach(function (b) {
    h += '<div class="mm-branch"><b>' + esc(b.title) + '</b>';
    b.items.forEach(function (x) { h += '<div>' + (x.blank ? '<span class="mm-blank">' + (x.hint ? esc(x.hint) + ' ' : '') + '________</span>' : esc(x.text)) + '</div>'; });
    h += '</div>';
  });
  return h + '</div>';
}
function runRetell(it, opt) {
  var stop = null, cancel = null, plays = 0; opt.fails = 0; bottom.innerHTML = '';
  var prepSec = opt.mode === 'exam' ? 120 : 60, recSec = opt.mode === 'exam' ? 120 : 120;
  view.innerHTML = '<div class="card"><h2>听三遍，看导图记要点</h2>' + mmHTML(it.mindmap) + '</div>' +
    '<div class="card"><div class="player"><button class="btn" id="play">▶ 播放第一遍</button><span class="playstate" id="ps"></span></div><div id="timer" class="timer"></div></div>' +
    '<div class="card hint" id="tip">第一遍抓大意，第二遍填横线，第三遍核对细节。</div>';
  function play(n) {
    $('#ps').textContent = '播放中（第 ' + n + ' 遍）…'; $('#play').disabled = true;
    stop = playAudio('/audio/' + it.audio, 1, 0, null, function () {
      plays = Math.max(plays, n); $('#play').disabled = false; $('#ps').textContent = '第 ' + n + ' 遍结束';
      if (n < 3) {
        if (opt.mode === 'exam') { $('#ps').textContent = '5 秒后播放第 ' + (n + 1) + ' 遍…'; setTimeout(function () { play(n + 1); }, 5000); }
        else { $('#play').textContent = '▶ 播放第 ' + (n + 1) + ' 遍'; }
      } else {
        $('#play').textContent = '▶ 再听一遍';
        if (opt.mode === 'exam') startPrep();
        else { bottom.innerHTML = '<button class="btn big orange" id="prep">开始准备（' + prepSec + ' 秒）</button>'; $('#prep').onclick = startPrep; }
      }
    });
  }
  $('#play').onclick = function () { play(plays + 1); };
  function startPrep() {
    bottom.innerHTML = ''; beep(1);
    $('#tip').innerHTML = '<b>准备时间 ' + prepSec + ' 秒</b>：对照导图，在心里把句子连起来。开头句：<i>' + esc(it.opening) + '</i>';
    cancel = countdown(prepSec, function (left) { timerBox('#timer', '准备 ', left, 10); }, startRec);
    bottom.innerHTML = '<button class="btn big green" id="go">准备好了，开始转述</button>';
    $('#go').onclick = function () { cancel(); startRec(); };
  }
  function startRec() {
    bottom.innerHTML = ''; beep(1);
    cancel = countdown(recSec, function (left) { timerBox('#timer', '转述中 ', left, 10); }, function () {});
    recBox.classList.remove('hide'); recHint.textContent = '用自己的话转述，最长 ' + recSec + ' 秒';
    Rec.start({ maxSec: recSec, recover: opt.fails > 0, stopText: '转述完点这里结束', onAuto: function (b) { cancel && cancel(); finishRec(b); } }).then(function () {
      recBtn.onclick = function () { finishRec(); };
    }).catch(function (e) { recError(e, startRec); });
    recBtn.onclick = function () { finishRec(); };
  }
  function finishRec(blob) {
    if (cancel) cancel(); recBtn.disabled = true; recHint.textContent = '识别与评分中…（约十几秒）'; stopAudio();
    (blob ? Promise.resolve(blob) : Rec.stop()).then(function (blob) {
      recBox.classList.add('hide'); recBtn.disabled = false;
      var dur = blobDur(blob);
      if (dur < 2) {
        var skip = function () { grade({ type: 'retell', item_id: it.id, transcript: '', words: 0, duration: 0, mode: 'exam', exam_id: opt.examId }).then(function (res) { showRetellResult(it, opt, res); }).catch(function () { showRetellResult(it, opt, { unrecognized: true, score: 0 }); }); };
        var m = shortRec(opt, dur, startRec, skip); if (m) $('#tip').innerHTML = '<div class="offline">' + m + '</div>';
        return;
      }
      recognize(blob).then(function (r) { return grade({ type: 'retell', item_id: it.id, transcript: r.text, words: r.words, duration: dur, mode: opt.mode || 'practice', exam_id: opt.examId }); })
        .then(function (res) { showRetellResult(it, opt, res); })
        .catch(function (e) { $('#tip').innerHTML = '<div class="offline">出错：' + esc(e.message) + '</div>'; bottom.innerHTML = '<button class="btn big" id="again">重试</button>'; $('#again').onclick = function () { runRetell(it, opt); }; });
    });
  }
  if (opt.mode === 'exam') setTimeout(function () { play(1); }, 1000);
  else { $('#play').textContent = '▶ 播放第 1 遍（共 3 遍）'; }
}
function showRetellResult(it, opt, res) {
  if (opt.onNext) { // 模拟考：不即时反馈
    view.innerHTML = '<div class="card center"><div class="metrics">转述已记录，进入短文朗读…</div></div>'; bottom.innerHTML = '';
    setTimeout(opt.onNext, 1200); return;
  }
  var html;
  if (res.unrecognized) html = '<div class="band 未识别">未识别</div><div class="metrics">' + esc(res.msg) + '</div>';
  else html = '<div class="score-box"><div class="score-big">' + res.score + '<small> / 10</small></div><div class="band ' + res.band + '">' + res.band + '</div></div>' +
    '<div class="metrics">开头句：' + (res.opening_hit ? '<span class="tag good">说出来了</span>' : '<span class="tag bad">漏了</span>') +
    ' · 要点 ' + res.hit_ids.length + ' / ' + it.points.length + ' · 语速 ' + res.wpm + ' 词/分' + (res.issues.length ? '<br>注意：' + res.issues.map(esc).join('；') : '') + '</div>' +
    '<ul class="points">' + it.points.map(function (p) { var ok = res.hit_ids.indexOf(p.id) >= 0; return '<li class="' + (ok ? 'ok' : 'no') + '">' + (ok ? '✓ ' : '✗ ') + esc(p.text) + '</li>'; }).join('') + '</ul>' +
    (res.comment ? '<div class="metrics">老师点评：' + esc(res.comment) + '</div>' : '') +
    '<div class="metrics small">你说的：<span class="ansi">' + esc(res.transcript) + '</span></div>' +
    '<div class="metrics small">参考范文：' + esc(it.sample) + '</div>' + srcHTML(it.source);
  view.innerHTML = '<div class="card"><h2>转述结果</h2>' + html + '</div><div class="card"><h2>导图</h2>' + mmHTML(it.mindmap) + '</div>';
  bottom.innerHTML = '<div class="btn-row"><button class="btn secondary" id="again">再练一篇</button><button class="btn" id="home">回首页</button></div>';
  var a = $('#again'); if (a) a.onclick = function () { Views.retell(); }; var h = $('#home'); if (h) h.onclick = home;
}

/* ---------------- 朗读 ---------------- */
Views.read = function () {
  api('GET', '/api/items?type=read&count=1').then(function (items) {
    if (!items.length) { view.innerHTML = '<div class="card">题库里还没有朗读短文。</div>'; return; }
    runRead(items[0], { mode: 'practice' });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function passageHTML(it, res) {
  if (!res || res.unrecognized) return esc(it.text);
  var missed = res.missed || [], subs = res.substituted || [];
  function is(w, arr) { var t = w.toLowerCase().replace(/’/g, "'"); return arr.some(function (x) { return x === t || x === t.replace(/e$/, '') || x + 'e' === t; }); }
  return esc(it.text).split(/([A-Za-z][A-Za-z'’-]*)/).map(function (w, k) {
    if (k % 2 === 0) return w;
    if (is(w, subs)) return '<u class="wrong">' + w + '</u>';
    if (is(w, missed)) return '<u class="miss">' + w + '</u>';
    return w;
  }).join('');
}
function runRead(it, opt) {
  var cancel = null; opt.fails = 0; bottom.innerHTML = '';
  var prepSec = opt.prepSec || 90, recSec = opt.recSec || 120; // 中考 90 秒准备 / 2 分钟朗读；高考 60 秒 / 90 秒
  view.innerHTML = '<div class="card"><div class="hint">约 ' + it.words + ' 词 · ' + esc(it.topic || '') + '</div><div class="passage">' + esc(it.text) + '</div></div>' +
    (it.audio ? '<div class="card"><div class="player"><button class="btn" id="listen">🔊 听一遍真人原声</button><span class="playstate" id="ps"></span></div></div>' : '') +
    (opt.questions ? '<div class="card"><b>读完后口头回答 3 个问题：</b>' + opt.questions.map(function (q) { return '<div>• ' + esc(q.question) + '</div>'; }).join('') + '</div>' : '') +
    '<div class="card"><div id="timer" class="timer"></div><div class="hint">考试时：' + prepSec + ' 秒准备，' + Math.round(recSec / 60 * 10) / 10 + ' 分钟内读完。</div></div>';
  var l = $('#listen'); if (l) l.onclick = function () { $('#ps').textContent = '播放中…'; playAudio('/audio/' + it.audio, 1, 0, null, function () { $('#ps').textContent = ''; }); };
  if (opt.mode === 'exam') { beep(1); cancel = countdown(prepSec, function (left) { timerBox('#timer', '准备 ', left, 10); }, startRec);
    bottom.innerHTML = '<button class="btn big green" id="go">准备好了，开始朗读</button>'; $('#go').onclick = function () { cancel(); startRec(); }; }
  else { bottom.innerHTML = '<button class="btn big green" id="go">我准备好了，开始朗读</button>'; $('#go').onclick = startRec; }
  function startRec() {
    bottom.innerHTML = ''; beep(1);
    cancel = countdown(recSec, function (left) { timerBox('#timer', '朗读中 ', left, 15); }, function () {});
    recBox.classList.remove('hide'); recHint.textContent = '大声、清楚地朗读，最长 ' + Math.round(recSec / 60) + ' 分钟';
    Rec.start({ maxSec: recSec, recover: opt.fails > 0, stopText: '读完了点这里结束', onAuto: function (b) { cancel && cancel(); finishRec(b); } }).then(function () { recBtn.onclick = function () { finishRec(); }; }).catch(function (e) { recError(e, startRec); });
    recBtn.onclick = function () { finishRec(); };
  }
  function finishRec(blob) {
    if (cancel) cancel(); recBtn.disabled = true; recHint.textContent = '识别与评分中…（约十几秒）'; stopAudio();
    (blob ? Promise.resolve(blob) : Rec.stop()).then(function (blob) {
      recBox.classList.add('hide'); recBtn.disabled = false;
      var dur = blobDur(blob);
      if (dur < 3) {
        var skip = function () { grade({ type: 'read', item_id: it.id, transcript: '', words: 0, duration: 0, mode: 'exam', exam_id: opt.examId }).then(function (res) { showReadResult(it, opt, res); }).catch(function () { showReadResult(it, opt, { unrecognized: true, score: 0, msg: '未作答' }); }); };
        var m = shortRec(opt, dur, startRec, skip); if (m) $('#timer').innerHTML = '<div class="offline">' + m + '</div>';
        return;
      }
      recognize(blob).then(function (r) { return grade({ type: 'read', item_id: it.id, transcript: r.text, words: r.words, duration: dur, mode: opt.mode || 'practice', exam_id: opt.examId }); })
        .then(function (res) { showReadResult(it, opt, res); })
        .catch(function (e) { $('#timer').innerHTML = '<div class="offline">出错：' + esc(e.message) + '</div>'; bottom.innerHTML = '<div class="btn-row"><button class="btn big" id="again">重试</button><button class="btn secondary" id="back2">返回</button></div>'; $('#again').onclick = startRec; $('#back2').onclick = back; });
    });
  }
}
function showReadResult(it, opt, res) {
  var html;
  if (res.unrecognized) html = '<div class="band 未识别">未识别</div><div class="metrics">' + esc(res.msg) + '</div><div class="passage">' + passageHTML(it) + '</div>';
  else html = '<div class="score-box"><div class="score-big">' + res.score + '<small> / ' + (res.full || 9) + '</small></div><div class="band ' + res.band + '">' + res.band + '</div></div>' +
    '<div class="metrics">完整度 ' + Math.round(res.coverage * 100) + '% · 准确度 ' + Math.round(res.accuracy * 100) + '% · 语速 ' + res.wpm + ' 词/分 · 用时 ' + Math.round(res.speech_sec) + ' 秒</div>' +
    (res.missed.length ? '<div>漏读/读错：' + res.missed.slice(0, 15).map(function (w) { return '<span class="tag bad">' + esc(w) + '</span>'; }).join('') + '</div>' : '<span class="tag good">没有漏读</span>') +
    '<div class="metrics">' + res.tips.map(function (t) { return '• ' + esc(t); }).join('<br>') + '</div>' +
    (res.feedback ? '<div class="metrics">老师点评：' + esc(res.feedback) + '</div>' : '') +
    '<div class="metrics small">你读的：<span class="ansi">' + esc(res.transcript) + '</span></div>' +
    '<div class="passage mt">' + passageHTML(it, res) + '</div><div class="hint"><span class="tag bad">红</span>=读错 <span class="tag" style="background:#fff1c2;color:#8a5a00">黄</span>=漏读</div>' + srcHTML(it.source);
  if (opt.onNext) { // 模拟考：不即时反馈，直接出成绩单
    view.innerHTML = '<div class="card center"><div class="metrics">' + (res.unrecognized ? '没识别到朗读内容（记 0 分），' : '朗读已记录，') + esc(opt.nextText || '正在生成成绩单…') + '</div></div>';
    bottom.innerHTML = ''; setTimeout(opt.onNext, 1200); return;
  }
  view.innerHTML = '<div class="card"><h2>朗读结果</h2>' + html + '</div>';
  bottom.innerHTML = '<div class="btn-row"><button class="btn secondary" id="again">再读一遍</button><button class="btn" id="next">换一篇</button><button class="btn secondary" id="home">回首页</button></div>';
  var a = $('#again'); if (a) a.onclick = function () { runRead(it, opt); }; var n = $('#next'); if (n) n.onclick = function () { Views.read(); }; var h = $('#home'); if (h) h.onclick = home;
}

/* ---------------- 模拟考 ---------------- */
Views.exam = function () {
  Promise.all([api('GET', '/api/items?type=choice&count=9&prefer=bj'), api('GET', '/api/items?type=qa&count=6&bygroup=1&prefer=bj'),
               api('GET', '/api/items?type=retell&count=1&prefer=bj'), api('GET', '/api/items?type=read&count=1&prefer=bj')]).then(function (r) {
    // 新题型每段材料 2 题：老真题一段 3 题的只取前 2 题
    var ch = groupChoices(r[0]).map(function (g) { return g.qs.length > 2 ? { audio: g.audio, text: g.text, topic: g.topic, qs: g.qs.slice(0, 2) } : g; })
      .sort(function (a, b) { return a.qs.length - b.qs.length; }).slice(0, 3), qa = r[1], rt = r[2][0], rd = r[3][0], miss = [];
    var qaGroups = {}; qa.forEach(function (q) { qaGroups[q.group || q.id] = 1; });
    if (ch.length < 3) miss.push('听后选择 ' + ch.length + '/3 段'); if (qa.length < 6) miss.push('听后回答 ' + qa.length + '/6 问');
    if (!rt) miss.push('转述 0/1'); if (!rd) miss.push('朗读 0/1');
    view.innerHTML = '<div class="card"><h2>模拟考 · 按官方流程</h2>' +
      '<div class="metrics">一、听后选择：3 段材料各播两遍，每段 2 题，三选一（9 分）<br>二、听后回答：' + Object.keys(qaGroups).length + ' 段对话各播两遍，共 ' + qa.length + ' 问（其中一段 2 问，不重播），每题 <b>10 秒</b>内口头回答（12 分）<br>三、听后转述：听 3 遍，看导图，准备 2 分钟，2 分钟内转述（10 分）<br>四、短文朗读：准备 90 秒，2 分钟内朗读（9 分）</div>' +
      (miss.length ? '<div class="offline mt">题库还不全：' + miss.join('，') + '。这次能练多少练多少。</div>' : '') +
      '<div class="hint mt">考试中不能回改；听后回答会自动开始录音，请准备好。全程约 30 分钟，中途别退出。</div></div>';
    bottom.innerHTML = '<button class="btn big" id="start">开始考试</button>';
    $('#start').onclick = function () {
      primeAudio(); bottom.innerHTML = '';
      var ex = { mode: 'exam', examId: 'E' + Date.now() };
      function toRetell() { if (rt) runRetell(rt, { mode: 'exam', examId: ex.examId, onNext: toRead }); else toRead(); }
      function toRead() { if (rd) runRead(rd, { mode: 'exam', examId: ex.examId, onNext: function () { Views.examResult(ex.examId); } }); else Views.examResult(ex.examId); }
      runChoice(ch, 0, { mode: 'exam', examId: ex.examId, onNext: function () { if (!qa.length) return toRetell(); runQA(qa, 0, { mode: 'exam', examId: ex.examId, onNext: toRetell }); } });
    };
  }).catch(function (e) { view.innerHTML = offline(e); });
};
/* 模拟考成绩单 */
function examBand(total, full) { var p = full ? total / full * 100 : 0; return p >= 85 ? '优秀' : p >= 72 ? '良好' : p >= 60 ? '合格' : '待加强'; }
Views.examResult = function (id) {
  api('GET', '/api/exam?id=' + encodeURIComponent(id)).then(function (e) {
    var keys = Object.keys(e.sections);
    if (!keys.length) { view.innerHTML = '<div class="card center">这场考试没有记录。</div>'; bottom.innerHTML = '<button class="btn big" id="home">回首页</button>'; $('#home').onclick = home; return; }
    var band = examBand(e.total, e.full), gk = e.kind === 'gaokao';
    view.innerHTML = (e.done ? '' : '<div class="card offline">这场考试没有考完（中途退出），只有已做题目的记录；分数不代表完整成绩。</div>') +
      '<div class="card center"><div class="hint">' + (gk ? '高考' : '') + '模拟考成绩单 · ' + esc(fmtDate(e.started)) + '</div><div class="score-big">' + e.total + '<small> / ' + e.full + ' 分</small></div><div class="band ' + band + '">' + band + '</div>' +
      '<div class="metrics small">错 ' + e.wrong + ' 题 · 85% 以上优秀，72% 以上良好，60% 以上合格</div></div>' +
      keys.map(function (k) {
        var s = e.sections[k];
        return '<div class="card"><h2>' + esc(s.name) + '　<span class="small muted">' + s.score + ' / ' + s.full + ' 分</span></h2>' +
          s.items.map(function (it, i) {
            var h = '<div class="mt"><b>' + (i + 1) + '. ' + esc(it.question || TYPE_NAME[k]) + '</b>' + (it.score != null ? ' <span class="small muted">' + it.score + ' 分</span>' : '') + '</div>';
            if (k === 'choice') {
              h += (it.options || []).map(function (o, j) { var c = 'ABC'[j] === (it.answer || ' ').charAt(0), m = 'ABC'[j] === (it.mine || ' ').charAt(0); return '<div class="small' + (c ? '' : m && !it.correct ? ' muted' : ' muted') + '">' + (c ? '✓ ' : m && !it.correct ? '✗ ' : '　') + 'ABC'[j] + '. ' + esc(o) + (m && !it.correct ? '（你选的）' : '') + '</div>'; }).join('') +
                (it.explain ? '<div class="metrics small">解析：' + esc(it.explain) + '</div>' : '');
            } else if (k === 'gkrecord' && it.table) {
              h += recordTableHTML(it.table, it.cells || [], it.answers || []);
            } else {
              h += '<div class="metrics small">你说的：<span class="ansi">' + esc(it.mine || '（没有识别到内容）') + '</span></div>' +
                (it.ref ? '<div class="metrics small">参考：' + esc(Array.isArray(it.ref) ? it.ref.join(' / ') : it.ref) + '</div>' : '') +
                (it.issues && it.issues.length ? '<div>' + it.issues.map(function (x) { return '<span class="tag bad">' + esc(x) + '</span>'; }).join('') + '</div>' : '') +
                (it.comment ? '<div class="metrics small">点评：' + esc(it.comment) + '</div>' : '');
            }
            return h;
          }).join('') + '</div>';
      }).join('') + (function () { // 材料署名：去重后列在成绩单最下面
        var seen = {}, srcs = [];
        keys.forEach(function (k) { e.sections[k].items.forEach(function (it) { if (it.source && !seen[it.source]) { seen[it.source] = 1; srcs.push(it.source); } }); });
        return srcs.length ? '<div class="card hint">材料来源：' + srcs.map(esc).join('；') + '</div>' : '';
      })();
    bottom.innerHTML = '<div class="btn-row"><button class="btn secondary" id="wrong">去错题本</button><button class="btn" id="home">回首页</button></div>';
    $('#wrong').onclick = function () { show('wrong'); }; $('#home').onclick = home;
  }).catch(function (e2) { view.innerHTML = offline(e2); });
};

/* ---------------- 真题研习 ---------------- */
Views.papers = function (openId) {
  api('GET', '/api/papers').then(function (ps) {
    if (openId) { var hit = ps.filter(function (x) { return x.id === openId; })[0]; if (hit) { showPaper(hit); return; } }
    if (!ps.length) { view.innerHTML = '<div class="card">还没有录入真题回忆版。</div>'; return; }
    view.innerHTML = '<div class="card hint">考生回忆版（非官方原文）。先看题目自己说一遍，再对照答案。</div>' +
      ps.map(function (p, i) { return '<div class="card"><div class="hint">' + esc(p.date || '') + ' · ' + esc(p.format || '') + '</div><h2>' + esc(p.title || p.id) + '</h2>' +
        (p.papers || []).map(function (pp) { return '<div class="small muted">' + esc(pp.name) + '　' + esc(pp.sessions || '') + '</div>'; }).join('') +
        '<button class="btn secondary mt" data-i="' + i + '">查看</button></div>'; }).join('');
    $$('button[data-i]').forEach(function (b) { b.onclick = function () { showPaper(ps[+b.dataset.i]); }; });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function mdPlain(s) { return String(s || '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1'); }
function showPaper(p) {
  var nm = { choice: '听后选择', qa: '听后回答', record: '听后记录（2024 届以前的旧题型）', retell: '听后转述', read: '朗读短文', topic: '话题' };
  view.innerHTML = '<div class="card"><div class="hint">' + esc(p.date || '') + ' · ' + esc(p.format || '') + '</div><h2>' + esc(p.title || p.id) + '</h2>' +
    (p.notes || []).map(function (n) { return '<div class="hint">• ' + esc(mdPlain(n)) + '</div>'; }).join('') + '</div>' +
    (p.papers || []).map(function (pp) {
      return '<div class="card"><h2>' + esc(pp.name) + ' <span class="small muted">' + esc(pp.sessions || '') + '</span></h2>' +
        Object.keys(pp.parts || {}).map(function (k) {
          var v = pp.parts[k], arr = Array.isArray(v) ? v : [v];
          return '<div class="mt"><b>' + (nm[k] || k) + '</b></div>' + arr.map(function (a, i) { return '<div class="small">' + (arr.length > 1 ? (i + 1) + '. ' : '') + esc(mdPlain(a)) + '</div>'; }).join('');
        }).join('') +
        (pp.source ? '<div class="hint mt">来源：' + esc(mdPlain(pp.source)) + '</div>' : '') + '</div>';
    }).join('');
  bottom.innerHTML = '<button class="btn big secondary" id="back">返回</button>'; $('#back').onclick = back;
}

/* ---------------- 错题本 ---------------- */
Views.wrong = function () {
  api('GET', '/api/wrongbook').then(function (ws) {
    if (!ws.length) { view.innerHTML = '<div class="card center"><div style="font-size:40px">🎉</div>错题本是空的，继续加油！</div>'; return; }
    view.innerHTML = ws.map(function (w, i) {
      var last = w.last && w.last.result ? w.last.result : null, my = last ? (last.transcript || '') : '';
      var long = w.type === 'retell' || w.type === 'read' || w.type === 'gkretell';
      var title = long ? (TYPE_NAME[w.type] + (w.topic ? '：' + w.topic : '')) : (w.question || (TYPE_NAME[w.type] + (w.topic ? '：' + w.topic : '')));
      var score = last && last.score != null ? '（' + (long ? last.score + ' 分' : last.score + '%') + '）' : '';
      return '<div class="card"><div class="hint">' + TYPE_NAME[w.type] + ' · 错 ' + w.wrong_count + ' 次</div><div>' + esc(title) + '</div>' +
        (w.options ? '<div class="small muted">' + w.options.map(function (o, k) { return 'ABC'[k] + '. ' + esc(o); }).join('　') + '</div>' : '') +
        (my ? '<div class="metrics small">你上次' + score + '：' + esc(my.length > 90 ? my.slice(0, 90) + '…' : my) + '</div>' : '') +
        (long ? '' : '<div class="metrics small">正确：' + esc(w.answer || (w.ref_answers || []).join(' / ')) + '</div>' + (w.answers ? '<div class="metrics small">表格答案：' + esc(w.answers.join(' / ')) + '</div>' : '')) +
        '<div class="btn-row"><button class="btn secondary" data-m="' + i + '">已掌握</button><button class="btn" data-p="' + i + '">重练</button></div></div>';
    }).join('');
    $$('button[data-m]').forEach(function (b) { b.onclick = function () { var w = ws[+b.dataset.m]; api('POST', '/api/wrongbook/master', { type: w.type, item_id: w.item_id }).then(function () { Views.wrong(); }); }; });
    $$('button[data-p]').forEach(function (b) { b.onclick = function () { practiceItem(ws[+b.dataset.p]); }; });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function practiceItem(w) {
  api('GET', '/api/item?type=' + w.type + '&id=' + encodeURIComponent(w.item_id)).then(function (it) {
    if (it.error) { view.innerHTML = '<div class="offline">题目不存在</div>'; return; }
    if (w.type === 'choice') runChoice([{ audio: it.audio, text: it.text, qs: [it] }], 0, { mode: 'practice' });
    else if (w.type === 'qa') runQA([it], 0, { mode: 'practice' });
    else if (w.type === 'retell') runRetell(it, { mode: 'practice' });
    else if (w.type === 'gkrecord') runRecord(it, { mode: 'practice' });
    else if (w.type === 'gkretell') runGKRetell(it, { mode: 'practice' });
    else if (w.type === 'gkqa') runGKQ([it], 0, { mode: 'practice' });
    else runRead(it, { mode: 'practice' });
  });
}

/* ---------------- 学习报告 ---------------- */
Views.report = function () {
  api('GET', '/api/home').then(function (s) {
    var bt = s.by_type;
    view.innerHTML = '<div class="card"><h2>最近 30 天</h2><div class="metrics">今天 ' + s.today.count + ' 次 · 连续 ' + s.streak + ' 天 · 待重练错题 ' + s.wrong_open + ' 道</div></div>' +
      ['choice', 'qa', 'retell', 'read'].map(function (k) {
        var v = bt[k];
        return '<div class="card"><div><b>' + TYPE_NAME[k] + '</b> <span class="small muted">' + (v.count ? '近 ' + v.count + ' 次 · 平均 ' + v.avg + '%' : '还没练过') + '</span></div>' +
          (v.count ? '<div class="bars mt">' + v.recent.map(function (p) { return '<div class="bcol"><div class="bar" style="height:' + Math.max(4, Math.round(p * 0.8)) + 'px;background:' + barColor(p) + '"></div></div>'; }).join('') + '</div>' +
            '<div class="small muted">最近 ' + v.recent.length + ' 次得分（每根柱子是一次）</div><div class="hint mt">' + (v.avg >= 80 ? '状态很好，保持。' : v.avg >= 60 ? '基本达标，继续练细节。' : '还比较吃力，建议每天专项练 10 分钟。') + '</div>'
           : '<div class="hint mt">还没练过，回首页选这个题型开始。</div>') + '</div>';
      }).join('') +
      '<div class="card hint">分数是练习估算，用来看趋势；考试以考场系统为准。</div>';
    bottom.innerHTML = '<button class="btn big secondary" id="home">回首页</button>'; $('#home').onclick = home;
    api('GET', '/api/exams').then(function (es) {
      es = (es || []).slice().reverse();
      if (!es.length) return;
      var c = document.createElement('div'); c.className = 'card';
      c.innerHTML = '<h2>模拟考记录</h2>' + es.map(function (e) { var b = examBand(e.total, e.full); return '<div class="small" style="padding:8px 0;border-bottom:1px solid #e5e9f2">' + (e.kind === 'gaokao' ? '<span class="tag">高考</span> ' : '') + esc(fmtDate(e.started)) + '　<b>' + e.total + '</b> / ' + e.full + ' 分　' + (e.done ? '<span class="band ' + b + '">' + b + '</span>' : '<span class="band 待加强">未完成</span>') + '　<a href="#result/' + esc(e.id) + '" data-e="' + esc(e.id) + '">看成绩单</a></div>'; }).join('');
      view.insertBefore(c, view.lastElementChild);
      c.querySelectorAll('a[data-e]').forEach(function (a) { a.onclick = function (ev) { ev.preventDefault(); show('examResult', a.getAttribute('data-e')); }; });
    }).catch(function () {});
  }).catch(function (e) { view.innerHTML = offline(e); });
};

/* ================= 高考听说（北京卷）：听后记录 / 回答问题 / 高考模拟考 ================= */
/* 官方结构（research/01 §4）：听后选择 4 段×1 题播一遍 + 5 段×2 题播两遍（21 分）；听后记录 4 空（6 分）；
   听后转述基于表格（2 分钟准备，2 分钟，9 分）；短文朗读（60 秒准备，90 秒，8 分）+ 回答问题 3 题×30 秒（6 分）。共 50 分约 35 分钟。 */
Views.gk = function () {
  Promise.all([api('GET', '/api/items?type=gkrecord&count=99'), api('GET', '/api/items?type=gkqa&count=99')]).then(function (r) {
    var passages = {}; r[1].forEach(function (q) { passages[q.read_id] = 1; });
    view.innerHTML = '<div class="card"><h2>高考英语听说机考（北京卷）</h2>' +
      '<div class="metrics">满分 50 分 · 约 35 分钟 · 考试时间：2026 年 12 月 12 日（第一次）、2027 年 3 月 20 日（第二次）</div>' +
      '<div class="hint mt">一、听后选择：4 段短对话各 1 题播一遍 + 5 段对话各 2 题播两遍（15 题，21 分）<br>二、听后记录：看表格 1 分钟，听两遍，填 4 个空（6 分）<br>三、听后转述：根据表格，准备 2 分钟，转述 2 分钟（9 分）<br>四、短文朗读：准备 1 分钟，朗读 90 秒（8 分）<br>五、回答问题：根据短文口头回答 3 题，每题 30 秒（6 分）</div></div>' +
      '<div class="grid">' +
      '<div class="tile" onclick="show(\'gkRecord\')"><div class="ico">📋</div><div class="name">听后记录</div><div class="sub">填表 4 空 · ' + r[0].length + ' 篇</div></div>' +
      '<div class="tile" onclick="show(\'gkqa\')"><div class="ico">💬</div><div class="name">回答问题</div><div class="sub">读短文答 3 问 · ' + Object.keys(passages).length + ' 篇</div></div>' +
      '<div class="tile wide" onclick="show(\'gkExam\')"><div class="ico">📝</div><div class="name">高考模拟考</div><div class="sub">按官方流程 · 约 35 分钟 · 50 分</div></div>' +
      '</div>' +
      '<div class="card hint">说明：本机没有高考真题录音。听后选择、听后记录用北京中考真题的真人录音按高考题型组卷（对话比高考略长）；朗读和回答问题用原创短文。分数是练习估算，以考场系统为准。</div>';
    bottom.innerHTML = '<button class="btn big secondary" id="home">回首页</button>'; $('#home').onclick = home;
  }).catch(function (e) { view.innerHTML = offline(e); });
};
/* 表格：mode = blank（横线带编号）/ fill（填好答案） */
function tableHTML(tb, mode) {
  var h = '<table class="gktb"><tr><th colspan="2" class="gktb-title">' + esc(tb.title) + '</th></tr><tr><th class="gktb-h">' + esc(tb.header[0]) + '</th><th class="gktb-h">' + esc(tb.header[1]) + '</th></tr>';
  var n = 0;
  tb.rows.forEach(function (r) {
    h += '<tr><td>' + esc(r[0]) + '</td><td class="gktb-v">';
    if (typeof r[1] === 'string') h += esc(r[1]);
    else { n++; h += mode === 'fill' ? '<b>' + esc(r[1].answer) + '</b>' : '<span class="mm-blank">(' + n + ') ________</span>'; }
    h += '</td></tr>';
  });
  return h + '</table>';
}
/* 成绩单里的表格：每个空显示“我填的 / 正确答案” */
function recordTableHTML(tb, cells, answers) {
  var h = '<table class="gktb"><tr><th colspan="2" class="gktb-title">' + esc(tb.title) + '</th></tr>';
  var k = 0;
  tb.rows.forEach(function (r) {
    var cell;
    if (typeof r[1] === 'string') cell = esc(r[1]);
    else { var c = cells[k] || {}; k++; cell = '<span class="' + (c.correct ? 'gk-ok' : 'gk-no') + '">' + esc(c.mine || '（没填）') + '</span>' + (c.correct ? '' : ' → <b>' + esc(c.answer != null ? c.answer : '') + '</b>'); }
    h += '<tr><td>' + esc(r[0]) + '</td><td class="gktb-v">' + cell + '</td></tr>';
  });
  return h + '</table>';
}
/* 软键盘弹出后把输入框滚到键盘上方：K8 的 Activity 是全屏的，adjustResize 不生效（窗口不缩小），只能自己算。
   键盘高度按真机实测约 460px；再给页面底部留白，保证输入框一定能滚上来。 */
function focusInput(el) {
  document.body.classList.add('typing');
  setTimeout(function () {
    var y = el.getBoundingClientRect().top + window.pageYOffset + el.offsetHeight - (window.innerHeight - 470);
    if (y > 0) window.scrollTo(0, y);
  }, 350);
}
function blurInput() { setTimeout(function () { var a = document.activeElement; if (!a || a.tagName !== 'INPUT') document.body.classList.remove('typing'); }, 100); }
function recordInputs(n) {
  var h = '';
  for (var i = 0; i < n; i++) h += '<div class="gkin-row"><span class="gkin-n">' + (i + 1) + '.</span><input type="text" class="gkin" id="rin' + i + '" maxlength="40" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="第 ' + (i + 1) + ' 个空"></div>';
  return h;
}
Views.gkRecord = function () {
  api('GET', '/api/items?type=gkrecord&count=1').then(function (items) {
    if (!items.length) { view.innerHTML = '<div class="card">题库里还没有听后记录题。</div>'; return; }
    runRecord(items[0], { mode: 'practice' });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function runRecord(it, opt) {
  var stop = null, cancel = null, n = it.answers.length, done = false; opt.fails = 0; bottom.innerHTML = '';
  var ex = opt.mode === 'exam';
  view.innerHTML = '<div class="card"><div class="hint">' + (ex ? '听后记录（6 分）· 先看表格，再听两遍录音，然后填空' : '听后记录 · 专项练习 · 听两遍录音，然后填空') + '</div><div id="timer" class="timer"></div>' + tableHTML(it.table, 'blank') + '</div>' +
    '<div class="card"><div class="player"><button class="btn" id="play">▶ 播放录音（两遍）</button><span class="playstate" id="ps"></span></div></div>' +
    '<div class="card" id="inc"><h2>填空（每空 1 个单词或数字）</h2>' + recordInputs(n) + '<div id="tip"></div></div>';
  $$('.gkin').forEach(function (el) { el.onfocus = function () { focusInput(el); }; el.onblur = blurInput; });
  function play() {
    if (stop) stop();
    if (ex) $('#play').disabled = true;
    $('#ps').textContent = '播放中…';
    stop = playAudio('/audio/' + it.audio, 2, 5, function (a, b) { if (a && a < b) $('#ps').textContent = '第 ' + (a + 1) + ' 遍…'; }, function () {
      $('#ps').textContent = '播放完毕，开始填空'; if (ex) startTyping(); else { $('#timer').textContent = ''; bottom.innerHTML = '<button class="btn big green" id="sub">填好了，提交</button>'; $('#sub').onclick = function () { submit(false); }; }
    });
  }
  $('#play').onclick = play;
  function collect() { var a = []; for (var i = 0; i < n; i++) { var el = $('#rin' + i); a.push(el ? el.value.trim() : ''); } return a; }
  function submit(auto) {
    if (done) return; done = true; if (cancel) cancel();
    bottom.innerHTML = ''; $('#tip').innerHTML = '<div class="metrics">' + (auto ? '时间到，自动提交。' : '') + '提交中…</div>';
    grade({ type: 'gkrecord', item_id: it.id, answers: collect(), mode: opt.mode || 'practice', exam_id: opt.examId }).then(function (res) {
      if (opt.onNext) { view.innerHTML = '<div class="card center"><div class="metrics">记录已提交，进入听后转述…</div></div>'; setTimeout(opt.onNext, 1200); return; }
      showRecordResult(it, opt, res);
    }).catch(function (e) { done = false; $('#tip').innerHTML = '<div class="offline">提交失败：' + esc(e.message) + '</div>' + (ex ? '' : '<button class="btn big green" id="sub">填好了，提交</button>'); var s = $('#sub'); if (s) s.onclick = function () { submit(false); }; });
  }
  function startTyping() {
    $('#timer').textContent = '90 秒内填完 4 个空'; beep(1);
    bottom.innerHTML = '<button class="btn big green" id="sub">填好了，提交</button>'; $('#sub').onclick = function () { submit(false); };
    cancel = countdown(90, function (left) { timerBox('#timer', '填空倒计时 ', left, 10); }, function () { submit(true); });
    try { $('#rin0').focus(); } catch (e) {}
  }
  if (ex) {
    bottom.innerHTML = '<button class="btn big" id="ready">看好了，播放录音</button>'; $('#ready').onclick = function () { if (cancel) cancel(); play(); };
    cancel = countdown(60, function (left) { timerBox('#timer', '先看表格 ', left, 10); }, play);
  } else { $('#timer').textContent = ''; $('#ps').textContent = '听两遍录音后填空'; bottom.innerHTML = '<button class="btn big green hide" id="sub">填好了，提交</button>'; $('#sub').onclick = function () { submit(false); }; }
}
function showRecordResult(it, opt, res) {
  var html = '<div class="score-box"><div class="score-big">' + res.score + '<small> / 6</small></div><div class="band ' + res.band + '">' + res.band + '</div></div>' + recordTableHTML(it.table, res.cells || [], res.answers || []);
  view.innerHTML = '<div class="card"><h2>记录结果</h2>' + html + '</div><div class="card"><h2>原文</h2><div class="passage small">' + esc(it.text) + '</div></div>';
  bottom.innerHTML = '<div class="btn-row"><button class="btn secondary" id="again">再练一篇</button><button class="btn" id="gk">回高考首页</button></div>';
  $('#again').onclick = function () { Views.gkRecord(); }; $('#gk').onclick = function () { show('gk'); };
}
/* ---------------- 回答问题（读短文 → 口头答 3 问，每题 30 秒） ---------------- */
Views.gkqa = function () {
  api('GET', '/api/items?type=gkqa&count=3&bygroup=same').then(function (items) {
    if (!items.length) { view.innerHTML = '<div class="card">题库里还没有回答问题。</div>'; return; }
    runGKQ(items, 0, { mode: 'practice' });
  }).catch(function (e) { view.innerHTML = offline(e); });
};
function runGKQ(items, i, opt) {
  var it = items[i], cancel = null; opt.fails = 0; bottom.innerHTML = '';
  var ex = opt.mode === 'exam', maxSec = 30;
  view.innerHTML = '<div class="card"><div class="hint">回答问题 · 第 ' + (i + 1) + ' / ' + items.length + ' 题 · 限时 ' + maxSec + ' 秒</div><h2>' + esc(it.question) + '</h2><div id="timer" class="timer"></div><div id="tip" class="hint">' + (ex ? '请用完整的句子回答。' : '先在下面的短文里找到答案，再用完整的句子说出来。') + '</div></div>' +
    '<div class="card"><h2>短文</h2><div class="passage">' + esc(it.text) + '</div></div>';
  function startRec() {
    bottom.innerHTML = ''; beep(1);
    recBox.classList.remove('hide'); recHint.textContent = '限时 ' + maxSec + ' 秒，到时自动结束';
    cancel = countdown(maxSec, function (left) { timerBox('#timer', '回答倒计时 ', left, 3); });
    Rec.start({ maxSec: maxSec, recover: opt.fails > 0, onAuto: function (b, sec) { if (cancel) cancel(); finishRec(b); } }).then(function () {
      recBtn.onclick = function () { finishRec(); };
    }).catch(function (e) { recError(e, startRec); });
    recBtn.onclick = function () { finishRec(); };
  }
  function finishRec(blob) {
    if (cancel) cancel(); recBtn.disabled = true; recHint.textContent = '识别中…（几秒到十几秒）'; stopAudio();
    (blob ? Promise.resolve(blob) : Rec.stop()).then(function (blob) {
      recBox.classList.add('hide'); recBtn.disabled = false;
      var dur = blobDur(blob);
      if (dur < 0.5) {
        var skip = function () { grade({ type: 'gkqa', item_id: it.id, transcript: '', words: 0, duration: 0, mode: 'exam', exam_id: opt.examId }).then(function (res) { showGKQResult(items, i, opt, res); }).catch(function () { showGKQResult(items, i, opt, { unrecognized: true, score: 0, msg: '未作答' }); }); };
        var m = shortRec(opt, dur, startRec, skip); if (m) $('#tip').innerHTML = '<div class="offline">' + m + '</div>';
        return;
      }
      recognize(blob).then(function (r) { return grade({ type: 'gkqa', item_id: it.id, transcript: r.text, words: r.words, duration: dur, mode: opt.mode || 'practice', exam_id: opt.examId }); })
        .then(function (res) { showGKQResult(items, i, opt, res); })
        .catch(function (e) { $('#tip').innerHTML = '<div class="offline">出错：' + esc(e.message) + '</div>'; bottom.innerHTML = '<button class="btn big" id="again">重试</button>'; $('#again').onclick = function () { runGKQ(items, i, opt); }; });
    });
  }
  if (ex) setTimeout(startRec, 1500);
  else { bottom.innerHTML = '<button class="btn big green" id="go">开始回答（录音）</button>'; $('#go').onclick = startRec; }
}
function showGKQResult(items, i, opt, res) {
  $('#timer').textContent = '';
  if (opt.onNext) {
    $('#tip').outerHTML = '<div class="card center" id="result"><div class="metrics">已记录，' + (i + 1 < items.length ? '下一题…' : '正在生成成绩单…') + '</div></div>';
    setTimeout(function () { if (i + 1 < items.length) runGKQ(items, i + 1, opt); else opt.onNext(items.length); }, 1000);
    return;
  }
  var html;
  if (res.unrecognized) html = '<div class="band 未识别">未识别</div><div class="metrics">' + esc(res.msg) + '</div>';
  else html = '<div class="score-box"><div class="score-big">' + res.score + '<small> / 2</small></div><div class="band ' + res.band + '">' + res.band + '</div></div>' +
    '<div class="metrics">你说的：<span class="ansi">' + esc(res.transcript) + '</span></div>' +
    '<div class="metrics">参考答案：<b>' + res.ref_answers.map(esc).join(' / ') + '</b></div>' +
    (res.issues && res.issues.length ? '<div>注意：' + res.issues.map(function (x) { return '<span class="tag bad">' + esc(x) + '</span>'; }).join('') + '</div>' : '<div class="tag good">关键信息完整</div>') +
    srcHTML(items[i].source);
  $('#tip').outerHTML = '<div class="card" id="result"><h2>结果</h2>' + html + '</div>';
  $('#result').scrollIntoView();
  bottom.innerHTML = '<div class="btn-row"><button class="btn secondary" id="again">再答一次</button><button class="btn" id="next">' + (i + 1 < items.length ? '下一题 →' : '完成') + '</button></div>';
  $('#again').onclick = function () { runGKQ(items, i, opt); }; $('#next').onclick = function () { if (i + 1 < items.length) runGKQ(items, i + 1, opt); else show('gk'); };
}
/* ---------------- 听后转述（高考：基于表格，不再放录音） ---------------- */
function runGKRetell(it, opt) {
  var cancel = null; opt.fails = 0; bottom.innerHTML = '';
  var ex = opt.mode === 'exam', prepSec = ex ? 120 : 120, recSec = 120;
  view.innerHTML = '<div class="card"><div class="hint">听后转述（9 分）· 根据表格内容转述</div>' + tableHTML(it.table, 'fill') + '</div>' +
    '<div class="card"><div id="timer" class="timer"></div><div id="tip" class="hint"><b>准备 ' + prepSec + ' 秒</b>：把表格里每一行的信息都用完整的句子说出来，再补充录音里的细节。开头句：<i>' + esc(it.opening) + '</i></div></div>';
  function startPrep() {
    beep(1); bottom.innerHTML = '<button class="btn big green" id="go">准备好了，开始转述</button>'; $('#go').onclick = function () { if (cancel) cancel(); startRec(); };
    cancel = countdown(prepSec, function (left) { timerBox('#timer', '准备 ', left, 10); }, startRec);
  }
  function startRec() {
    bottom.innerHTML = ''; beep(1);
    cancel = countdown(recSec, function (left) { timerBox('#timer', '转述中 ', left, 10); }, function () {});
    recBox.classList.remove('hide'); recHint.textContent = '用自己的话转述，最长 2 分钟';
    Rec.start({ maxSec: recSec, recover: opt.fails > 0, stopText: '转述完点这里结束', onAuto: function (b) { if (cancel) cancel(); finishRec(b); } }).then(function () { recBtn.onclick = function () { finishRec(); }; }).catch(function (e) { recError(e, startRec); });
    recBtn.onclick = function () { finishRec(); };
  }
  function finishRec(blob) {
    if (cancel) cancel(); recBtn.disabled = true; recHint.textContent = '识别与评分中…（约十几秒）'; stopAudio();
    (blob ? Promise.resolve(blob) : Rec.stop()).then(function (blob) {
      recBox.classList.add('hide'); recBtn.disabled = false;
      var dur = blobDur(blob);
      if (dur < 2) {
        var skip = function () { grade({ type: 'gkretell', item_id: it.id, transcript: '', words: 0, duration: 0, mode: 'exam', exam_id: opt.examId }).then(function (res) { showGKRetellResult(it, opt, res); }).catch(function () { showGKRetellResult(it, opt, { unrecognized: true, score: 0 }); }); };
        var m = shortRec(opt, dur, startRec, skip); if (m) $('#tip').innerHTML = '<div class="offline">' + m + '</div>';
        return;
      }
      recognize(blob).then(function (r) { return grade({ type: 'gkretell', item_id: it.id, transcript: r.text, words: r.words, duration: dur, mode: opt.mode || 'practice', exam_id: opt.examId }); })
        .then(function (res) { showGKRetellResult(it, opt, res); })
        .catch(function (e) { $('#tip').innerHTML = '<div class="offline">出错：' + esc(e.message) + '</div>'; bottom.innerHTML = '<button class="btn big" id="again">重试</button>'; $('#again').onclick = function () { runGKRetell(it, opt); }; });
    });
  }
  if (ex) startPrep(); else { $('#timer').textContent = '先看表格，准备好了再开始'; bottom.innerHTML = '<button class="btn big orange" id="prep">开始准备（' + prepSec + ' 秒）</button>'; $('#prep').onclick = startPrep; }
}
function showGKRetellResult(it, opt, res) {
  if (opt.onNext) { view.innerHTML = '<div class="card center"><div class="metrics">转述已记录，进入短文朗读…</div></div>'; bottom.innerHTML = ''; setTimeout(opt.onNext, 1200); return; }
  var html;
  if (res.unrecognized) html = '<div class="band 未识别">未识别</div><div class="metrics">' + esc(res.msg) + '</div>';
  else html = '<div class="score-box"><div class="score-big">' + res.score + '<small> / 9</small></div><div class="band ' + res.band + '">' + res.band + '</div></div>' +
    '<div class="metrics">开头句：' + (res.opening_hit ? '<span class="tag good">说出来了</span>' : '<span class="tag bad">漏了</span>') +
    ' · 要点 ' + res.hit_ids.length + ' / ' + it.points.length + ' · 语速 ' + res.wpm + ' 词/分' + (res.issues.length ? '<br>注意：' + res.issues.map(esc).join('；') : '') + '</div>' +
    '<ul class="points">' + it.points.map(function (p) { var ok = res.hit_ids.indexOf(p.id) >= 0; return '<li class="' + (ok ? 'ok' : 'no') + '">' + (ok ? '✓ ' : '✗ ') + esc(p.text) + '</li>'; }).join('') + '</ul>' +
    (res.comment ? '<div class="metrics">老师点评：' + esc(res.comment) + '</div>' : '') +
    '<div class="metrics small">你说的：<span class="ansi">' + esc(res.transcript) + '</span></div>' +
    '<div class="metrics small">参考范文：' + esc(it.sample) + '</div>' + srcHTML(it.source);
  view.innerHTML = '<div class="card"><h2>转述结果</h2>' + html + '</div><div class="card"><h2>表格</h2>' + tableHTML(it.table, 'fill') + '</div><div class="card"><h2>原文</h2><div class="passage small">' + esc(it.text) + '</div></div>';
  bottom.innerHTML = '<div class="btn-row"><button class="btn secondary" id="again">再转述一次</button><button class="btn" id="gk">回高考首页</button></div>';
  $('#again').onclick = function () { runGKRetell(it, opt); }; $('#gk').onclick = function () { show('gk'); };
}
/* ---------------- 高考听后选择：读题/答题都计时，到时自动下一题 ---------------- */
function runGKChoice(groups, gi, opt) {
  var g = groups[gi], stop = null, c1 = null, c2 = null, submitted = false; opt.right = opt.right || 0;
  var once = opt.once, readSec = once ? 5 : 10, ansSec = once ? 5 : 10;
  function toNext() {
    if (submitted) return; submitted = true;
    if (c1) c1(); if (c2) c2(); if (stop) stop(); bottom.innerHTML = '';
    // 没点的题记为未作答（0 分），成绩单里才有完整题数
    g.qs.forEach(function (q) { if (!q.__done) grade({ type: 'choice', item_id: q.id, answer: '', mode: 'exam', exam_id: opt.examId }).catch(function () {}); });
    if (gi + 1 < groups.length) runGKChoice(groups, gi + 1, opt); else opt.onNext(opt.right);
  }
  view.innerHTML = '<div class="card"><div class="hint">听后选择 · ' + (once ? '第一节（播一遍）' : '第二节（播两遍）') + ' · 第 ' + (gi + 1) + ' / ' + groups.length + ' 段</div><div id="timer" class="timer"></div>' +
    '<div class="player mt"><span class="playstate" id="ps"></span></div></div>' +
    g.qs.map(function (q, k) {
      return '<div class="card" id="q' + k + '"><h2>' + (g.qs.length > 1 ? (k + 1) + '. ' : '') + esc(q.question) + '</h2>' +
        q.options.map(function (o, j) { return '<button class="opt" data-q="' + k + '" data-k="' + j + '">' + 'ABC'[j] + '. ' + esc(o) + '</button>'; }).join('') + '</div>';
    }).join('');
  bottom.innerHTML = '<button class="btn big" id="nx">下一题 →</button>'; $('#nx').onclick = toNext;
  function play() {
    $('#ps').textContent = '播放中…';
    stop = playAudio('/audio/' + g.audio, once ? 1 : 2, 1.5, function (a, b) { if (a && a < b) $('#ps').textContent = '第 ' + (a + 1) + ' 遍…'; }, function () {
      $('#ps').textContent = '请在 ' + ansSec + ' 秒内作答'; beep(1);
      c2 = countdown(ansSec, function (left) { timerBox('#timer', '答题倒计时 ', left, 3); }, toNext);
    });
  }
  $$('.opt').forEach(function (b) {
    b.onclick = function () {
      var k = +b.dataset.q, q = g.qs[k];
      if (q.__done) return;
      q.__done = true;
      $$('#q' + k + ' .opt').forEach(function (x) { x.classList.remove('sel'); }); b.classList.add('sel');
      grade({ type: 'choice', item_id: q.id, answer: 'ABC'[+b.dataset.k], mode: 'exam', exam_id: opt.examId }).then(function (r) { if (r.correct) opt.right++; }).catch(function () { q.__done = false; });
    };
  });
  c1 = countdown(readSec, function (left) { timerBox('#timer', '读题 ', left, 3); }, play);
}
Views.gkExam = function () {
  Promise.all([api('GET', '/api/items?type=choice&count=24&prefer=bj'), api('GET', '/api/items?type=gkrecord&count=1'), api('GET', '/api/items?type=gkqa&count=3&bygroup=same')])
    .then(function (r) {
      // 老真题一段 3 题的只取前 2 题；第二节要 5 段各 2 题，剩下的段做第一节（各 1 题，播一遍）
      var groups = groupChoices(r[0]).map(function (g) { return g.qs.length > 2 ? { audio: g.audio, text: g.text, topic: g.topic, qs: g.qs.slice(0, 2) } : g; });
      var two = groups.filter(function (g) { return g.qs.length >= 2; }).slice(0, 5), used = {};
      two.forEach(function (g) { used[g.qs[0].group || g.qs[0].id] = 1; });
      var one = groups.filter(function (g) { return !used[g.qs[0].group || g.qs[0].id]; }).slice(0, 4).map(function (g) { return { audio: g.audio, text: g.text, topic: g.topic, qs: [g.qs[0]] }; });
      var rec = r[1][0], qas = r[2], miss = [];
      if (one.length < 4) miss.push('第一节 ' + one.length + '/4 段'); if (two.length < 5) miss.push('第二节 ' + two.length + '/5 段');
      if (!rec) miss.push('听后记录 0/1'); if (qas.length < 3) miss.push('回答问题 ' + qas.length + '/3');
      return Promise.all([api('GET', '/api/item?type=gkretell&id=gk_rt_' + (rec ? rec.asset : '')), api('GET', '/api/item?type=read&id=' + encodeURIComponent(qas.length ? qas[0].read_id : ''))]).then(function (x) {
        var rt = (x[0] && !x[0].error) ? x[0] : null, rd = (x[1] && !x[1].error) ? x[1] : null;
        if (!rt) miss.push('转述 0/1'); if (!rd) miss.push('朗读 0/1');
        view.innerHTML = '<div class="card"><h2>高考模拟考 · 按官方流程</h2>' +
          '<div class="metrics">一、听后选择：' + one.length + ' 段对话各 1 题播一遍 + ' + two.length + ' 段对话各 2 题播两遍（读题 5/10 秒，答题 5/10 秒，到时自动下一题，21 分）<br>二、听后记录：看表格 1 分钟，听两遍，90 秒内打字填 4 个空（6 分）<br>三、听后转述：根据表格准备 2 分钟，转述 2 分钟（9 分）<br>四、短文朗读：准备 1 分钟，90 秒内朗读（8 分）<br>五、回答问题：口头回答 3 题，每题 30 秒（6 分）</div>' +
          (miss.length ? '<div class="offline mt">题库还不全：' + miss.join('，') + '。这次能练多少练多少。</div>' : '') +
          '<div class="hint mt">考试中不能回改，时间到了自动进入下一题；录音会自动开始，请准备好。全程约 35 分钟，中途别退出。</div></div>';
        bottom.innerHTML = '<button class="btn big" id="start">开始考试</button>';
        $('#start').onclick = function () {
          primeAudio(); bottom.innerHTML = '';
          var ex = { examId: 'G' + Date.now() };
          var toRecord = function () { if (rec) runRecord(rec, { mode: 'exam', examId: ex.examId, onNext: toRetell }); else toRetell(); };
          var toRetell = function () { if (rt) runGKRetell(rt, { mode: 'exam', examId: ex.examId, onNext: toRead }); else toRead(); };
          var toRead = function () { if (rd) runRead(rd, { mode: 'exam', examId: ex.examId, prepSec: 60, recSec: 90, questions: qas, nextText: '进入回答问题…', onNext: toQ }); else toQ(); };
          var toQ = function () { if (qas.length) runGKQ(qas, 0, { mode: 'exam', examId: ex.examId, onNext: function () { Views.examResult(ex.examId); } }); else Views.examResult(ex.examId); };
          var step2 = function () { if (two.length) runGKChoice(two, 0, { examId: ex.examId, once: false, onNext: toRecord }); else toRecord(); };
          if (one.length) runGKChoice(one, 0, { examId: ex.examId, once: true, onNext: step2 }); else step2();
        };
      });
    }).catch(function (e) { view.innerHTML = offline(e); });
};

window.show = show; window.home = home; window.back = back;
window.setStage = setStage; window.getStage = getStage;   // 首页学段切换（inline onclick 要用）
window.openIenglish = openIenglish; window.brightSet = brightSet;
})();
