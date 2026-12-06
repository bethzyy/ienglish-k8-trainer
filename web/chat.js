/* AI 学习助手（K8 版）— 兼容 Android 7 的 WebView 56：纯 ES5（没有箭头函数、let、模板串、?. ??）。 */
(function () {
'use strict';

var $ = function (s, el) { return (el || document).querySelector(s); };
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
function fmtTime(t) {
  var d = new Date(t), p = function (n) { return (n < 10 ? '0' : '') + n; };
  return (d.getMonth() + 1) + '月' + d.getDate() + '日 ' + p(d.getHours()) + ':' + p(d.getMinutes());
}

/* ========== 1. Markdown / 公式 ========== */
var SYM = { times: '×', div: '÷', cdot: '·', pm: '±', mp: '∓', le: '≤', leq: '≤', ge: '≥', geq: '≥', ne: '≠', neq: '≠', approx: '≈', equiv: '≡',
  infty: '∞', pi: 'π', alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', Delta: 'Δ', epsilon: 'ε', theta: 'θ', lambda: 'λ', mu: 'μ', rho: 'ρ', sigma: 'σ', phi: 'φ', omega: 'ω', Omega: 'Ω',
  angle: '∠', triangle: '△', perp: '⊥', parallel: '∥', sim: '∽', cong: '≌', because: '∵', therefore: '∴', circ: '°', degree: '°', propto: '∝', in: '∈', notin: '∉', subseteq: '⊆', subset: '⊂',
  cup: '∪', cap: '∩', emptyset: '∅', varnothing: '∅', rightarrow: '→', to: '→', Rightarrow: '⇒', implies: '⇒', leftrightarrow: '⇔', Leftrightarrow: '⇔', iff: '⇔', quad: ' ', qquad: '  ',
  ln: 'ln', log: 'log', lg: 'lg', sin: 'sin', cos: 'cos', tan: 'tan', cot: 'cot', sec: 'sec', csc: 'csc', arcsin: 'arcsin', arccos: 'arccos', arctan: 'arctan', max: 'max', min: 'min', gcd: 'gcd',
  ldots: '…', cdots: '⋯', dots: '…', prime: '′', ast: '∗', star: '⋆' };

/* 把 LaTeX 写法换成能直接显示的 HTML（输入已做 HTML 转义）。loose=true 用在普通文字里（不处理单个下划线，避免误伤 file_name 这种写法）。 */
function latex(s, loose) {
  s = s.replace(/\\\\/g, '<br>').replace(/\\left\s*|\\right\s*/g, '').replace(/\\[,;!:]/g, ' ').replace(/\\quad|\\qquad/g, ' ')
    .replace(/\\(begin|end)\{[a-zA-Z*]+\}/g, '').replace(/&amp;/g, ' ');
  if (!loose) s = s.replace(/\{[lcr|\s]+\}/g, ' ');
  s = s.replace(/\\(text|mathrm|mathbf|textit|operatorname)\{([^{}]*)\}/g, '$2');
  s = s.replace(/\\dfrac|\\tfrac/g, '\\frac').replace(/\^\\(circ|degree)/g, '<sup>°</sup>');
  s = s.replace(/\^\{([^{}]*)\}/g, '<sup>$1</sup>').replace(/\^([0-9a-zA-Z+\-=])/g, '<sup>$1</sup>');
  s = s.replace(/_\{([^{}]*)\}/g, '<sub>$1</sub>');
  if (!loose) s = s.replace(/_([0-9a-zA-Z])/g, '<sub>$1</sub>');
  s = s.replace(/\\sqrt\[([^\[\]]*)\]\{([^{}]*)\}/g, '<sup>$1</sup>√($2)').replace(/\\sqrt\{([^{}]*)\}/g, '√($1)');
  for (var k = 0; k < 3; k++) { var t = s.replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, '($1)/($2)'); if (t === s) break; s = t; }
  s = s.replace(/\\overline\{([^{}]*)\}/g, '<span class="ol">$1</span>').replace(/\\bar\{([^{}]*)\}/g, '<span class="ol">$1</span>');
  s = s.replace(/\\overrightarrow\{([^{}]*)\}/g, '<span class="vec">$1</span>').replace(/\\overrightarrow\s*([A-Za-z]{2})/g, '<span class="vec">$1</span>').replace(/\\vec\{([^{}]*)\}/g, '<span class="vec">$1</span>');
  s = s.replace(/\\boxed\{([^{}]*)\}/g, '<span class="boxed">$1</span>');
  s = s.replace(/\\([a-zA-Z]+)/g, function (w, n) { return Object.prototype.hasOwnProperty.call(SYM, n) ? SYM[n] : ''; });
  s = s.replace(/\\([%$#_{}])/g, '$1');
  return s;
}

/* 找到 cmd{...}（花括号可嵌套）并替换成 fn(内容) */
function replaceBraced(s, cmd, fn) {
  var out = '', i = 0, k;
  while ((k = s.indexOf(cmd + '{', i)) >= 0) {
    var depth = 0, j = k + cmd.length;
    for (; j < s.length; j++) {
      var c = s.charAt(j);
      if (c === '{') depth++; else if (c === '}') { depth--; if (depth === 0) break; }
    }
    if (j >= s.length) break;
    out += s.slice(i, k) + fn(s.slice(k + cmd.length + 1, j));
    i = j + 1;
  }
  return out + s.slice(i);
}

function mdInline(s) {
  s = esc(s);
  s = s.replace(/&lt;br\s*\/?&gt;/gi, '<br>');   // 模型有时直接写 <br>：转义后是 &lt;br&gt;，这里换回换行（其它标签仍然只当文字显示）
  var keep = [];
  function hold(html) { keep.push(html); return '\u0001' + (keep.length - 1) + '\u0001'; }
  s = replaceBraced(s, '\\boxed', function (inner) { return hold('<span class="boxed">' + latex(inner) + '</span>'); });
  s = s.replace(/\$\$([^$]+)\$\$/g, function (w, m) { return hold('<span class="mbox">' + latex(m) + '</span>'); });
  s = s.replace(/\\\[([\s\S]+?)\\\]/g, function (w, m) { return hold('<span class="mbox">' + latex(m) + '</span>'); });
  s = s.replace(/\\\(([\s\S]+?)\\\)/g, function (w, m) { return hold('<span class="m">' + latex(m) + '</span>'); });
  s = s.replace(/\$([^$\n]+?)\$/g, function (w, m) { return hold('<span class="m">' + latex(m) + '</span>'); });
  s = s.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, function (w, a, b) { return hold(latex('\\frac{' + a + '}{' + b + '}')); });
  s = s.replace(/`([^`\n]+)`/g, function (w, m) { return '<code>' + m + '</code>'; });
  s = s.replace(/\*\*([^*\n]+?)\*\*/g, function (w, m) { return '<b>' + m + '</b>'; });
  s = s.replace(/\u0001(\d+)\u0001/g, function (w, i) { return keep[+i]; });
  return s;
}

/* 段落 / 标题 / 列表 / 表格 / 分隔线（没写完的内容按普通段落处理，流式输出时不会闪烁） */
function mdBlock(src) {
  var lines = String(src || '').split('\n'), out = [], para = [], i = 0, n = lines.length, m, l, t;
  function flush() { if (para.length) { out.push('<p>' + mdInline(para.join('<br>')) + '</p>'); para = []; } }
  while (i < n) {
    l = lines[i]; t = l.trim();
    if (!t) { flush(); i++; continue; }
    if ((m = /^(#{1,6})\s+(.*)$/.exec(t))) { flush(); var lv = Math.min(5, m[1].length + 1); out.push('<h' + lv + '>' + mdInline(m[2]) + '</h' + lv + '>'); i++; continue; }
    if (/^([-*]\s*){3,}$|^_{3,}$/.test(t)) { flush(); out.push('<hr>'); i++; continue; }
    if (t.charAt(0) === '>') {   // 引用块：整段合成一个灰底块
      flush();
      var q = [];
      while (i < n && lines[i].trim().charAt(0) === '>') { q.push(lines[i].trim().replace(/^>\s?/, '')); i++; }
      out.push('<p class="quote">' + mdInline(q.join('<br>')) + '</p>');
      continue;
    }
    if (/^\s*([-*+•]|\d+[.、)])\s+/.test(l)) {
      flush();
      var ordered = /^\s*\d/.test(l), items = [], curIt = null;
      while (i < n) {
        var mm = /^\s*([-*+•]|\d+[.、)])\s+(.*)$/.exec(lines[i]);
        if (mm) { curIt = mm[2]; items.push(curIt); }
        else if (lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && curIt !== null) items[items.length - 1] += '<br>' + lines[i].trim();
        else if (!lines[i].trim()) { if (i + 1 < n && /^\s*([-*+•]|\d+[.、)])\s+/.test(lines[i + 1])) { i++; continue; } break; }
        else break;
        i++;
      }
      var lis = '';
      for (var k = 0; k < items.length; k++) lis += '<li>' + mdInline(items[k]) + '</li>';
      out.push((ordered ? '<ol>' : '<ul>') + lis + (ordered ? '</ol>' : '</ul>'));
      continue;
    }
    if (t.charAt(0) === '|' && t.charAt(t.length - 1) === '|') {
      flush();
      var rows = [];
      while (i < n) {
        var rt = lines[i].trim();
        if (!(rt.charAt(0) === '|' && rt.charAt(rt.length - 1) === '|')) break;
        if (!/^\|[\s:|-]+\|$/.test(rt)) rows.push(rt);
        i++;
      }
      var th = '<table>';
      for (var r = 0; r < rows.length; r++) {
        var cells = rows[r].slice(1, -1).split('|'), tag = r === 0 ? 'th' : 'td', rh = '';
        for (var c = 0; c < cells.length; c++) rh += '<' + tag + '>' + mdInline(cells[c].trim()) + '</' + tag + '>';
        th += '<tr>' + rh + '</tr>';
      }
      out.push(th + '</table>');
      continue;
    }
    para.push(l); i++;
  }
  flush();
  return out.join('');
}

/* 代码块：```plot {JSON} 画函数图；```svg 画几何图；其他当普通代码 */
function md(src) {
  var parts = String(src || '').split('```'), out = '', i;
  for (i = 0; i < parts.length; i++) {
    if (i % 2 === 0) { out += mdBlock(parts[i]); continue; }
    var seg = parts[i], nl = seg.indexOf('\n'), closed = i + 1 < parts.length, lang = '', code = seg;
    if (nl < 0) { if (!closed) { out += mdBlock(seg); continue; } }
    else { lang = seg.slice(0, nl).trim().toLowerCase(); code = seg.slice(nl + 1); }
    if (closed && lang.indexOf('plot') >= 0) out += renderPlot(code);
    else if (closed && lang === 'svg') out += renderSvg(code);
    else out += '<pre class="code"><code>' + esc(code.replace(/\n$/, '')) + '</code></pre>';
  }
  return out;
}

/* ========== 2. 画图 ========== */
var FUNCS = {
  sin: Math.sin, cos: Math.cos, tan: Math.tan, asin: Math.asin, acos: Math.acos, atan: Math.atan, arcsin: Math.asin, arccos: Math.acos, arctan: Math.atan,
  sqrt: Math.sqrt, abs: Math.abs, ln: Math.log, exp: Math.exp, floor: Math.floor, ceil: Math.ceil, round: Math.round,
  log: function (x) { return Math.log(x) / Math.LN10; }, lg: function (x) { return Math.log(x) / Math.LN10; }
};

/* 把 "x^2-2*x-3" 这类表达式编译成函数；不合法返回 null。只认 x、数字、+ - * / ^、括号、常见函数。 */
function compileFn(src) {
  try {
    var s = String(src == null ? '' : src).replace(/^y\s*=/i, '').replace(/\*\*/g, '^').replace(/−/g, '-').replace(/×/g, '*').replace(/÷/g, '/')
      .replace(/π/g, 'pi').replace(/²/g, '^2').replace(/³/g, '^3').replace(/（/g, '(').replace(/）/g, ')').replace(/＋/g, '+').replace(/－/g, '-').replace(/＊/g, '*').replace(/／/g, '/');
    var toks = [], re = /\s*(?:(\d+\.?\d*|\.\d+)|([A-Za-z_][A-Za-z_0-9]*)|(.))/g, m;
    while ((m = re.exec(s))) {
      if (m[0] === '') break;
      if (m[1]) toks.push({ t: 'n', v: parseFloat(m[1]) }); else if (m[2]) toks.push({ t: 'id', v: m[2] }); else toks.push({ t: m[3] });
    }
    var p = 0;
    function peek() { return toks[p]; }
    function eat(v) { var t = peek(); if (t && t.t === v) { p++; return true; } return false; }
    function add(a, b) { return function (x) { return a(x) + b(x); }; }
    function sub(a, b) { return function (x) { return a(x) - b(x); }; }
    function mul(a, b) { return function (x) { return a(x) * b(x); }; }
    function div(a, b) { return function (x) { return a(x) / b(x); }; }
    function callFn(name, args) {
      var f = FUNCS[name.toLowerCase()];
      if (!f) throw 0;
      return function (x) { var a = []; for (var i = 0; i < args.length; i++) a.push(args[i](x)); return f.apply(null, a); };
    }
    function primary() {
      var t = peek(), v, e, args, name, a;
      if (!t) throw 0;
      if (eat('(')) { e = expr(); if (!eat(')')) throw 0; return e; }
      if (eat('|')) { a = expr(); if (!eat('|')) throw 0; return function (x) { return Math.abs(a(x)); }; }
      if (t.t === 'n') { p++; v = t.v; return function () { return v; }; }
      if (t.t === 'id') {
        p++; name = t.v;
        if (eat('(')) { args = [expr()]; while (eat(',')) args.push(expr()); if (!eat(')')) throw 0; return callFn(name, args); }
        if (name === 'x' || name === 'X' || name === 't') return function (x) { return x; };
        if (name === 'pi' || name === 'PI' || name === 'e' || name === 'E') { v = (name === 'e' || name === 'E') ? Math.E : Math.PI; return function () { return v; }; }
        throw 0;
      }
      throw 0;
    }
    function unary() { if (eat('-')) { var e = unary(); return function (x) { return -e(x); }; } if (eat('+')) return unary(); return power(); }
    function power() { var b = primary(); if (eat('^')) { var e = unary(); return function (x) { return Math.pow(b(x), e(x)); }; } return b; }
    function term() {
      var a = unary(), r, t;
      for (;;) {
        if (eat('*')) { r = unary(); a = mul(a, r); }
        else if (eat('/')) { r = unary(); a = div(a, r); }
        else { t = peek(); if (t && (t.t === 'n' || t.t === 'id' || t.t === '(')) { r = unary(); a = mul(a, r); } else break; }
      }
      return a;
    }
    function expr() {
      var a = term(), r;
      for (;;) {
        if (eat('+')) { r = term(); a = add(a, r); }
        else if (eat('-')) { r = term(); a = sub(a, r); }
        else break;
      }
      return a;
    }
    var f = expr();
    if (p !== toks.length) return null;
    f(1);
    return f;
  } catch (e) { return null; }
}

function parsePlot(code) {
  var s = String(code), i = s.indexOf('{'), depth = 0, inStr = false, escp = false, j, c;
  if (i < 0) return null;
  for (j = i; j < s.length; j++) {
    c = s.charAt(j);
    if (inStr) { if (escp) escp = false; else if (c === '\\') escp = true; else if (c === '"') inStr = false; continue; }
    if (c === '"') inStr = true;
    else if (c === '{') depth++;
    else if (c === '}') { depth--; if (depth === 0) break; }
  }
  if (depth !== 0) return null;
  try { var sp = JSON.parse(s.slice(i, j + 1)); return (sp && typeof sp === 'object') ? sp : null; } catch (e) { return null; }
}

function fmtNum(v) { if (!isFinite(v)) return ''; return String(Math.round(v * 1000) / 1000); }
function niceStep(r) {
  if (!(r > 0)) return 1;
  var pow = Math.pow(10, Math.floor(Math.log(r) / Math.LN10)), mm = r / pow, cands = [1, 2, 2.5, 5, 10];
  for (var k = 0; k < cands.length; k++) if (cands[k] >= mm - 1e-9) return cands[k] * pow;
  return 10 * pow;
}
function roundOut(v, up) {
  var a = Math.abs(v);
  if (a >= 4) return up ? Math.ceil(v) : Math.floor(v);
  if (a >= 0.4) return up ? Math.ceil(v * 2) / 2 : Math.floor(v * 2) / 2;
  return up ? Math.ceil(v * 10) / 10 : Math.floor(v * 10) / 10;
}

var figSeq = 0;
function plotSvg(sp) {
  var W = 560, H = 400, L = 48, R = 18, T = 18, B = 36, i, k;
  var colors = ['#2f6fed', '#e5484d', '#22a06b', '#f08c00', '#8b5cf6', '#0891b2'];
  var fns = [], raw = (sp && sp.fns) || [];
  if (typeof raw === 'string') raw = [raw];
  for (i = 0; i < raw.length && fns.length < 6; i++) { var f = compileFn(raw[i]); if (f) fns.push({ f: f, src: String(raw[i]) }); }
  var pts = [], rp = (sp && sp.points) || [];
  for (i = 0; i < rp.length; i++) {
    var p = rp[i];
    if (p && typeof p === 'object') {
      if (p.length >= 3) pts.push({ name: String(p[0] == null ? '' : p[0]), x: +p[1], y: +p[2] });
      else if (p.length === 2) pts.push({ name: '', x: +p[0], y: +p[1] });
    }
  }
  var x0 = -5, x1 = 5, y0 = -5, y1 = 5, autoY = true;
  function pair(a) { if (a && a.length === 2 && isFinite(+a[0]) && isFinite(+a[1]) && +a[1] > +a[0]) return [+a[0], +a[1]]; return null; }
  var xr = pair(sp && sp.x); if (xr) { x0 = xr[0]; x1 = xr[1]; }
  var yr = pair(sp && sp.y); if (yr) { y0 = yr[0]; y1 = yr[1]; autoY = false; }
  if (autoY) {
    var ys = [], N = 240;
    for (i = 0; i <= N; i++) { var xv = x0 + (x1 - x0) * i / N; for (k = 0; k < fns.length; k++) { var yv = fns[k].f(xv); if (isFinite(yv)) ys.push(yv); } }
    for (i = 0; i < pts.length; i++) if (isFinite(pts[i].y)) ys.push(pts[i].y);
    if (ys.length) {
      ys.sort(function (a, b) { return a - b; });
      var lo = ys[Math.floor(ys.length * 0.03)], hi = ys[Math.ceil(ys.length * 0.97) - 1];
      if (lo === hi) { lo -= 1; hi += 1; }
      var pad = (hi - lo) * 0.2;
      y0 = roundOut(lo - pad, false); y1 = roundOut(hi + pad, true);
      if (y0 > 0 && y0 < y1 - y0) y0 = 0;
      if (y1 < 0 && -y1 < y1 - y0) y1 = 0;
    }
  }
  var pw = W - L - R, ph = H - T - B;
  function X(x) { return L + (x - x0) / (x1 - x0) * pw; }
  function Y(y) { return T + ph - (y - y0) / (y1 - y0) * ph; }
  var ax = (0 >= y0 && 0 <= y1) ? Y(0) : (y0 > 0 ? T + ph : T);   // x 轴的位置（原点不在范围里就贴边）
  var ay = (0 >= x0 && 0 <= x1) ? X(0) : (x0 > 0 ? L : L + pw);
  var sx = niceStep((x1 - x0) / 8), sy = niceStep((y1 - y0) / 6);
  var id = 'pc' + (++figSeq), s = '';
  s += '<clipPath id="' + id + '"><rect x="' + L + '" y="' + T + '" width="' + pw + '" height="' + ph + '"/></clipPath>';
  s += '<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#fff"/>';
  var v, n, px, py;
  for (v = Math.ceil(x0 / sx - 1e-9) * sx, n = 0; v <= x1 + 1e-9 && n < 80; v += sx, n++) {
    px = X(v);
    s += '<line x1="' + px.toFixed(1) + '" y1="' + T + '" x2="' + px.toFixed(1) + '" y2="' + (T + ph) + '" stroke="#e3e8f0"/>';
    s += '<line x1="' + px.toFixed(1) + '" y1="' + ax.toFixed(1) + '" x2="' + px.toFixed(1) + '" y2="' + (ax + 5).toFixed(1) + '" stroke="#374151"/>';
    if (Math.abs(v) > sx / 2) s += '<text x="' + px.toFixed(1) + '" y="' + (T + ph + 18) + '" font-size="13" fill="#5b6475" text-anchor="middle">' + fmtNum(v) + '</text>';
  }
  for (v = Math.ceil(y0 / sy - 1e-9) * sy, n = 0; v <= y1 + 1e-9 && n < 80; v += sy, n++) {
    py = Y(v);
    s += '<line x1="' + L + '" y1="' + py.toFixed(1) + '" x2="' + (L + pw) + '" y2="' + py.toFixed(1) + '" stroke="#e3e8f0"/>';
    s += '<line x1="' + ay.toFixed(1) + '" y1="' + py.toFixed(1) + '" x2="' + (ay + 5).toFixed(1) + '" y2="' + py.toFixed(1) + '" stroke="#374151"/>';
    if (Math.abs(v) > sy / 2) s += '<text x="' + (L - 6) + '" y="' + (py + 4).toFixed(1) + '" font-size="13" fill="#5b6475" text-anchor="end">' + fmtNum(v) + '</text>';
  }
  var vl = (sp && sp.vlines) || [], hl = (sp && sp.hlines) || [];
  for (i = 0; i < vl.length; i++) if (isFinite(+vl[i]) && +vl[i] >= x0 && +vl[i] <= x1) s += '<line x1="' + X(+vl[i]).toFixed(1) + '" y1="' + T + '" x2="' + X(+vl[i]).toFixed(1) + '" y2="' + (T + ph) + '" stroke="#6b7280" stroke-width="1.5" stroke-dasharray="6 5"/>';
  for (i = 0; i < hl.length; i++) if (isFinite(+hl[i]) && +hl[i] >= y0 && +hl[i] <= y1) s += '<line x1="' + L + '" y1="' + Y(+hl[i]).toFixed(1) + '" x2="' + (L + pw) + '" y2="' + Y(+hl[i]).toFixed(1) + '" stroke="#6b7280" stroke-width="1.5" stroke-dasharray="6 5"/>';
  s += '<line x1="' + L + '" y1="' + ax.toFixed(1) + '" x2="' + (L + pw) + '" y2="' + ax.toFixed(1) + '" stroke="#374151" stroke-width="1.6"/>';
  s += '<polygon points="' + (L + pw) + ',' + ax.toFixed(1) + ' ' + (L + pw - 11) + ',' + (ax - 4.5).toFixed(1) + ' ' + (L + pw - 11) + ',' + (ax + 4.5).toFixed(1) + '" fill="#374151"/>';
  s += '<line x1="' + ay.toFixed(1) + '" y1="' + (T + ph) + '" x2="' + ay.toFixed(1) + '" y2="' + T + '" stroke="#374151" stroke-width="1.6"/>';
  s += '<polygon points="' + ay.toFixed(1) + ',' + T + ' ' + (ay - 4.5).toFixed(1) + ',' + (T + 11) + ' ' + (ay + 4.5).toFixed(1) + ',' + (T + 11) + '" fill="#374151"/>';
  s += '<text x="' + (L + pw - 6) + '" y="' + (ax - 9).toFixed(1) + '" font-size="16" font-style="italic" font-family="Times New Roman, serif" fill="#374151" text-anchor="end">x</text>';
  s += '<text x="' + (ay + 10).toFixed(1) + '" y="' + (T + 16) + '" font-size="16" font-style="italic" font-family="Times New Roman, serif" fill="#374151">y</text>';
  if (0 >= x0 && 0 <= x1 && 0 >= y0 && 0 <= y1) s += '<text x="' + (X(0) - 8).toFixed(1) + '" y="' + (Y(0) + 17).toFixed(1) + '" font-size="14" font-style="italic" font-family="Times New Roman, serif" fill="#374151" text-anchor="end">O</text>';
  for (k = 0; k < fns.length; k++) {
    var fn = fns[k].f, d = '', prev = null, N2 = 500, jump = (y1 - y0) * 2;
    for (i = 0; i <= N2; i++) {
      var xv2 = x0 + (x1 - x0) * i / N2, yv2 = fn(xv2);
      if (!isFinite(yv2)) { prev = null; continue; }
      var segCmd = (prev === null || Math.abs(yv2 - prev) > jump) ? 'M' : 'L';
      d += segCmd + X(xv2).toFixed(1) + ' ' + Y(yv2).toFixed(1) + ' ';
      prev = yv2;
    }
    if (d) s += '<path d="' + d + '" fill="none" stroke="' + colors[k % colors.length] + '" stroke-width="2.4" stroke-linejoin="round" clip-path="url(#' + id + ')"/>';
  }
  for (i = 0; i < pts.length; i++) {
    var pt = pts[i];
    if (!isFinite(pt.x) || !isFinite(pt.y)) continue;
    s += '<circle cx="' + X(pt.x).toFixed(1) + '" cy="' + Y(pt.y).toFixed(1) + '" r="4.5" fill="#e5484d" stroke="#fff" stroke-width="1.5"/>';
    if (pt.name) s += '<text x="' + (X(pt.x) + 7).toFixed(1) + '" y="' + (Y(pt.y) - 7).toFixed(1) + '" font-size="16" font-family="Times New Roman, serif" font-style="italic" fill="#1d2433">' + esc(pt.name) + '</text>';
  }
  for (k = 0; k < fns.length; k++) {
    var ly = T + 12 + k * 18, txt = fns[k].src;
    if (txt.length > 26) txt = txt.slice(0, 25) + '…';
    s += '<line x1="' + (L + pw - 150) + '" y1="' + ly + '" x2="' + (L + pw - 128) + '" y2="' + ly + '" stroke="' + colors[k % colors.length] + '" stroke-width="3"/>' +
      '<text x="' + (L + pw - 122) + '" y="' + (ly + 4) + '" font-size="13" fill="#374151" font-family="Consolas, Menlo, monospace">' + esc(txt) + '</text>';
  }
  return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + W + ' ' + H + '">' + s + '</svg>';
}

function renderPlot(code) {
  var sp = parsePlot(code);
  if (!sp) return '<pre class="code"><code>' + esc(String(code).replace(/\n$/, '')) + '</code></pre>';
  return '<div class="fig plot">' + plotSvg(sp) + '</div>';
}

/* 几何图：只保留安全的 svg 元素和属性（去 script / 事件 / 外链 / style），再原样嵌入 */
function cleanSvg(code) {
  var s = String(code), i = s.indexOf('<svg'), j = s.lastIndexOf('</svg>'), doc, root;
  if (i < 0 || j < 0) return null;
  s = s.slice(i, j + 6);
  try { doc = new DOMParser().parseFromString(s, 'image/svg+xml'); } catch (e) { return null; }
  root = doc.documentElement;
  if (!root || root.nodeName.toLowerCase() !== 'svg' || doc.getElementsByTagName('parsererror').length) return null;
  var bad = [], stack = [root], all = [];
  while (stack.length) {
    var el = stack.pop();
    all.push(el);
    var kids = el.children;
    for (var q = 0; q < kids.length; q++) {
      var nm = kids[q].nodeName.toLowerCase();
      if (nm === 'script' || nm === 'foreignobject' || nm === 'image' || nm === 'a' || nm === 'iframe' || nm === 'animation' || nm === 'set' || nm === 'animatetransform' || nm === 'animatemotion' || nm === 'style' || nm === 'use') bad.push(kids[q]);
      else stack.push(kids[q]);
    }
  }
  for (var b = 0; b < bad.length; b++) if (bad[b].parentNode) bad[b].parentNode.removeChild(bad[b]);
  for (var a = 0; a < all.length; a++) {
    if (!all[a].parentNode && all[a] !== root) continue;
    var e = all[a], names = [];
    for (var c = 0; c < e.attributes.length; c++) names.push(e.attributes[c].name);
    for (c = 0; c < names.length; c++) {
      var an = names[c], av = e.getAttribute(an), low = an.toLowerCase();
      if (/^on/i.test(an) || /xml:base|xmlns:xhtml/i.test(low)) { e.removeAttribute(an); continue; }
      if (low === 'href' || low === 'xlink:href') { if (!/^\s*#/.test(av)) e.removeAttribute(an); continue; }
      if ((low === 'style' && /url\s*\(|expression|javascript:/i.test(av)) || /url\s*\(\s*['"]?\s*(https?:|\/\/|data:|file:)/i.test(av)) { e.removeAttribute(an); }
    }
  }
  var node = document.importNode(root, true);
  if (!node.getAttribute('viewBox')) {
    var w = parseFloat(node.getAttribute('width')) || 400, h = parseFloat(node.getAttribute('height')) || 320;
    node.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
  }
  node.removeAttribute('width'); node.removeAttribute('height');
  node.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  return new XMLSerializer().serializeToString(node);
}
function renderSvg(code) {
  var s = cleanSvg(code);
  if (!s) return '<pre class="code"><code>' + esc(String(code).replace(/\n$/, '')) + '</code></pre>';
  return '<div class="fig">' + s + '</div>';
}

/* ========== 3. 存储 ========== */
var KEY = 'ai_helper_v1', S = loadStore(), seq = 0, lastModel = '';
function loadStore() {
  var s = { cur: null, list: [], deep: false }, raw, j;
  try {
    raw = localStorage.getItem(KEY);
    if (raw) { j = JSON.parse(raw); if (j) { s.cur = j.cur || null; s.list = j.list || []; s.deep = !!j.deep; } }
  } catch (e) {}
  if (!S_isList(s.list)) s.list = [];
  if (!s.cur || !S_isList(s.cur.msgs)) s.cur = newConv();
  return s;
}
function S_isList(a) { return !!a && typeof a === 'object' && typeof a.slice === 'function'; }
function saveStore() { try { localStorage.setItem(KEY, JSON.stringify({ cur: S.cur, list: S.list.slice(0, 40), deep: S.deep })); } catch (e) {} }
function newConv() { return { id: String(Date.now()) + '-' + Math.floor(Math.random() * 1e6), title: '', at: Date.now(), msgs: [] }; }
function stashCur() {   // 当前对话有内容就放进历史列表（按 id 去重）
  if (!S.cur || !S.cur.msgs.length) return;
  for (var i = 0; i < S.list.length; i++) if (S.list[i].id === S.cur.id) { S.list[i] = S.cur; return; }
  S.list.unshift(S.cur);
  if (S.list.length > 40) S.list.length = 40;
}

/* ========== 4. 录音（语音对话用：自动检测说完）========== */
var Mic = {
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
  }
};

function transcribe(blob, cb) {
  var xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/transcribe?lang=zh', true);
  xhr.onload = function () {
    var j = null;
    try { j = JSON.parse(xhr.responseText); } catch (e) {}
    cb(j && !j.error ? String(j.text || '').trim() : '');
  };
  xhr.onerror = function () { cb(''); };
  xhr.send(blob);
}

/* ========== 5. 朗读（语音合成）========== */
var sp = { seq: 0, stop: null, msgId: 0 };
function stopSpeak() {
  sp.seq++; sp.msgId = 0;
  if (sp.stop) { var f = sp.stop; sp.stop = null; f(); return true; }
  return false;
}
function beep(freq, dur) {
  var ctx = Mic.ctx;
  if (!ctx) { try { ctx = Mic.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; } }
  try {
    if (ctx.state !== 'running') ctx.resume();
    var o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime;
    o.frequency.value = freq;
    o.connect(g); g.connect(ctx.destination);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.1, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.start(t); o.stop(t + dur + 0.02);
  } catch (e) {}
}
function speak(text, onEnd, onStart) {
  var plain = speakable(text), token = ++sp.seq;
  stopSpeak(); token = sp.seq;
  if (!plain) { if (onEnd) onEnd(false); return; }
  var xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/tts', true);
  xhr.responseType = 'arraybuffer';
  xhr.setRequestHeader('Content-Type', 'application/json');
  xhr.onload = function () {
    if (token !== sp.seq) return;
    var ct = xhr.getResponseHeader('Content-Type') || '';
    if (xhr.status !== 200 || ct.indexOf('audio') < 0) {
      var msg = '朗读失败，等一会儿再试';
      try { msg = (JSON.parse(new TextDecoder('utf-8').decode(new Uint8Array(xhr.response))).error) || msg; } catch (e) {}
      hint(msg);
      if (onEnd) onEnd(false);
      return;
    }
    playWav(xhr.response, token, function (ok) { if (onEnd) onEnd(ok); });
  };
  xhr.onerror = function () { if (token !== sp.seq) return; hint('朗读失败：网络问题'); if (onEnd) onEnd(false); };
  xhr.send(JSON.stringify({ text: plain }));
}
function playWav(buf, token, onEnd) {
  var ctx = Mic.ctx;
  if (!ctx) { try { ctx = Mic.ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) {} }
  var fallback = function () {
    var u = URL.createObjectURL(new Blob([buf], { type: 'audio/wav' })), a = new Audio(u);
    sp.stop = function () { try { a.pause(); } catch (e) {} };
    a.onended = function () { URL.revokeObjectURL(u); if (token === sp.seq) { sp.stop = null; onEnd(true); } };
    a.play();
  };
  if (!ctx || !ctx.decodeAudioData) { fallback(); return; }
  if (ctx.state !== 'running') ctx.resume();
  ctx.decodeAudioData(buf, function (ab) {
    if (token !== sp.seq) return;
    var s = ctx.createBufferSource();
    s.buffer = ab; s.connect(ctx.destination);
    sp.stop = function () { try { s.stop(); } catch (e) {} };
    s.onended = function () { if (token === sp.seq) { sp.stop = null; onEnd(true); } };
    s.start();
  }, fallback);
}
/* 朗读用的纯文本：去掉代码块 / 图 / 标题符号 / 表格竖线，公式换成口语 */
function latexSpoken(s) {
  s = String(s);
  for (var k = 0; k < 3; k++) { var t = s.replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, '$1分之$2'); if (t === s) break; s = t; }
  s = s.replace(/\\sqrt\[([^\[\]]*)\]\{([^{}]*)\}/g, '$1次根号$2').replace(/\\sqrt\{([^{}]*)\}/g, '根号$1');
  s = s.replace(/\^\{([^{}]*)\}/g, '的$1次方').replace(/\^([0-9a-zA-Z])/g, '的$1次方');
  s = s.replace(/_\{([^{}]*)\}/g, '下标$1').replace(/_([0-9a-zA-Z])/g, '下标$1');
  s = s.replace(/\\times|×/g, '乘以').replace(/\\div|÷/g, '除以').replace(/≤/g, '小于等于').replace(/≥/g, '大于等于').replace(/≠/g, '不等于').replace(/≈/g, '约等于')
    .replace(/√/g, '根号').replace(/△/g, '三角形').replace(/∠/g, '角').replace(/∵/g, '因为').replace(/∴/g, '所以').replace(/⊥/g, '垂直于').replace(/∥/g, '平行于')
    .replace(/∽/g, '相似于').replace(/→/g, '推出').replace(/∞/g, '无穷大').replace(/π/g, '派').replace(/\\pi/g, '派');
  s = s.replace(/([0-9A-Za-z\)])\s*([=+\-])\s*([0-9A-Za-z\(])/g, function (w, a, op, b) { return a + (op === '=' ? '等于' : op === '+' ? '加' : '减') + b; });
  return s;
}
function speakable(text) {
  var s = String(text || '');
  s = s.replace(/```[\s\S]*?(```|$)/g, ' ').replace(/<svg[\s\S]*?<\/svg>/gi, ' ');
  s = s.replace(/\$\$([^$]+)\$\$/g, function (w, m) { return ' ' + latexSpoken(m) + ' '; });
  s = s.replace(/\\\[([\s\S]+?)\\\]/g, function (w, m) { return ' ' + latexSpoken(m) + ' '; });
  s = s.replace(/\\\(([\s\S]+?)\\\)/g, function (w, m) { return ' ' + latexSpoken(m) + ' '; });
  s = s.replace(/\$([^$\n]+?)\$/g, function (w, m) { return ' ' + latexSpoken(m) + ' '; });
  s = replaceBraced(s, '\\boxed', function (inner) { return latexSpoken(inner); });
  s = s.replace(/^\s{0,3}#{1,6}\s*/gm, '').replace(/\*\*|__|`/g, '').replace(/^\s*[-*+•]\s+/gm, '').replace(/^\s*\d+[.、)]\s*/gm, '').replace(/^\s*>\s?/gm, '');
  s = s.replace(/\|/g, ' ').replace(/!\[[^\]]*\]\([^)]*\)/g, ' ');
  s = latexSpoken(s).replace(/\s{2,}/g, ' ').replace(/([。！？；，])\1+/g, '$1').trim();
  if (s.length > 500) s = s.slice(0, 500) + '……';
  return s;
}

/* ========== 6. 对话 ========== */
var thread, inp, cur = null, paintTimer = null, hintTimer = null;
var PH = '有问题就问我，比如：怎么判断一个数能不能被 3 整除？';
var CHIPS = ['怎么判断一个数能不能被 3 整除？为什么？', '画出函数 y = x^2 - 2x - 3 的图像', '现在完成时和一般过去时有什么区别？各举一个例子', '我总是背不下来课文，有什么好办法？'];

function hint(msg) {
  var el = $('#hint');
  if (!el) return;
  el.textContent = msg || '';
  if (hintTimer) { clearTimeout(hintTimer); hintTimer = null; }
  if (msg) hintTimer = setTimeout(function () { el.textContent = ''; }, 4000);
}
function nearBottom() { return document.documentElement.scrollHeight - window.pageYOffset - window.innerHeight < 160; }
function scrollBottom(force) { if (force || nearBottom()) window.scrollTo(0, document.documentElement.scrollHeight); }

function msgHtml(m) {
  if (m.role === 'user') return '<div class="msg user" id="m' + m.id + '"><div class="bub">' + esc(m.content) + '</div></div>';
  return '<div class="msg ai" id="m' + m.id + '"><div class="bub">' + aiInner(m) + '</div></div>';
}
function aiInner(a) {
  var h = (!a.content && !a.error) ? '<div class="dots"><i></i><i></i><i></i></div>' : md(a.content) + (a.error ? '<div class="err">' + esc(a.error) + '</div>' : '');
  var tail = '';
  if (a.error && a.retry) tail = '<button class="mlink" data-act="retry" data-id="' + a.id + '">再试一次</button>';
  else if (a.content && !cur) tail = '<button class="mlink" data-act="speak" data-id="' + a.id + '">' + (sp.msgId === a.id ? '⏹ 停止朗读' : '🔊 朗读') + '</button>';
  if (a.model) tail = '<span class="msource">' + esc(a.model) + '</span>' + tail;
  return h + (tail ? '<div class="mtail">' + tail + '</div>' : '');
}
function paint(a, force) {
  if (paintTimer && !force) return;
  var run = function () {
    paintTimer = null;
    var el = document.getElementById('m' + a.id), stick = nearBottom();
    if (!el || !el.firstChild) return;
    el.firstChild.innerHTML = aiInner(a);
    if (stick) scrollBottom(true);
  };
  if (force) run(); else paintTimer = setTimeout(run, 70);
}
function repaintMsg(a) { var el = document.getElementById('m' + a.id); if (el && el.firstChild) el.firstChild.innerHTML = aiInner(a); }
function updateTag() { var el = $('#modelTag'); if (el) el.textContent = lastModel ? '回答模型：' + lastModel : (S.deep ? '套餐模型 glm-5.4' : '免费模型，不花套餐额度'); }
function welcomeHtml() {
  var h = '<div class="welcome"><div class="logo">🤖</div><h2>我是 AI 学习助手</h2><p>数学、语文、英语、物理、化学……不懂就问。打字，或者点一下左边的麦克风说话都行。</p><div class="chips">';
  for (var i = 0; i < CHIPS.length; i++) h += '<button class="chip" onclick="ask(\'' + CHIPS[i] + '\')">' + esc(CHIPS[i]) + '</button>';
  return h + '</div></div>';
}
function renderAll() {
  var msgs = S.cur.msgs, h = '', i;
  for (i = 0; i < msgs.length; i++) { msgs[i].id = ++seq; h += msgHtml(msgs[i]); }
  thread.innerHTML = h || welcomeHtml();
  scrollBottom(true);
  updateTag();
}
function setBusy(b) { var el = $('#btnSend'); if (el) el.textContent = b ? '停止' : '发送'; }

function ask(text, opt) {
  opt = opt || {};
  text = String(text || '').trim();
  if (!text || cur) return false;
  stopSpeak();
  var u = { id: ++seq, role: 'user', content: text }, a = { id: ++seq, role: 'assistant', content: '', model: '' };
  S.cur.msgs.push(u); S.cur.msgs.push(a);
  if (!S.cur.title) S.cur.title = text.slice(0, 24);
  if (!thread.querySelector('.msg')) thread.innerHTML = '';
  thread.insertAdjacentHTML('beforeend', msgHtml(u) + msgHtml(a));
  scrollBottom(true);
  saveStore();
  setBusy(true);
  if (vmode) vSet('thinking', '想一想…');
  var hist = [];
  for (var i = 0; i < S.cur.msgs.length - 1; i++) { var x = S.cur.msgs[i]; if (!x.error && x.content) hist.push({ role: x.role, content: x.content }); }   // 含本次提问（最后一条是助手占位）
  stream({ messages: hist, deep: S.deep, voice: !!opt.voice }, a, opt.done || null);
  return true;
}

function stream(body, a, cb) {
  var xhr = new XMLHttpRequest(), got = 0, buf = '', self = { xhr: xhr, m: a, done: false, aborted: false };
  cur = self;
  xhr.open('POST', '/api/chat', true);
  xhr.setRequestHeader('Content-Type', 'application/json');
  function handle(line) {
    if (!line) return;
    var j;
    try { j = JSON.parse(line); } catch (e) { return; }
    if (j.error) { a.error = j.error; a.retry = true; a.model = ''; paint(a, true); return; }
    if (j.m) {
      a.model = (String(j.m).indexOf('flash') >= 0 ? '免费模型 ' : '套餐 ') + j.m + (j.retry ? '（自动切换）' : '');
      lastModel = a.model; updateTag(); paint(a, true); return;
    }
    if (j.c) { a.content += j.c; paint(); }
    if (j.r) { a.reason = (a.reason || '') + j.r; }
    if (j.d) { self.done = true; }
  }
  function pump() {
    var s;
    try { s = xhr.responseText; } catch (e) { return; }
    if (s.length <= got) return;
    buf += s.slice(got); got = s.length;
    var lines = buf.split('\n');
    buf = lines.pop();
    for (var i = 0; i < lines.length; i++) handle(lines[i]);
  }
  function finish(aborted) {
    if (buf && buf.trim()) handle(buf);
    buf = '';
    if (cur !== self) return;
    cur = null;
    setBusy(false);
    if (aborted) { if (!a.content) { a.error = '已停止'; a.retry = true; } else a.error = ''; }
    else if (!self.done && !a.error) { a.error = a.content ? '（连接中断，回答可能不完整）' : '没收到回答，请检查网络后再试'; a.retry = true; }
    delete a.reason;
    paint(a, true);
    saveStore();
    if (cb && !aborted) cb(a);
  }
  xhr.onprogress = pump;
  xhr.onload = function () { pump(); finish(false); };
  xhr.onerror = function () { finish(false); };
  xhr.onabort = function () { finish(true); };
  xhr.send(JSON.stringify(body));
}
function stopStream() { if (cur) cur.xhr.abort(); }
function sendInput() {
  var t = inp.value.trim();
  if (!t) return;
  inp.value = '';
  autosize();
  if (!ask(t)) inp.value = t;
}
function autosize() { inp.style.height = '48px'; inp.style.height = Math.min(150, inp.scrollHeight) + 'px'; scrollBottom(); }
function speakMsg(id) {
  var a = null;
  for (var i = 0; i < S.cur.msgs.length; i++) if (S.cur.msgs[i].id === id) { a = S.cur.msgs[i]; break; }
  if (!a || !a.content) return;
  if (sp.msgId === id) { stopSpeak(); repaintMsg(a); return; }
  stopSpeak();
  sp.msgId = id;
  repaintMsg(a);
  speak(a.content, function () { sp.msgId = 0; repaintMsg(a); });
}

/* ---------- 麦克风：点一下进入语音对话；再点一下回到打字 ---------- */
function enterVoice() {
  if (vmode) { exitVoice(); return; }
  stopStream();
  vmode = true;
  stopSpeak();
  hint('');
  document.body.classList.add('vmode');
  inp.blur();                                   // 收起软键盘，不然会挡住语音面板
  document.body.classList.remove('typing');
  $('#voice').classList.remove('hide');
  $('#composer').classList.add('hide');
  $('#btnVoice').textContent = '✕ 退出语音';
  $('#vLast').textContent = '';
  scrollBottom(true);
  listen();
}

/* ========== 7. 语音对话：只有点了「🎙 语音」才进来。点一下麦克风说一句 → 自动检测说完 → 回答并朗读 → 停下等下一次点。
   朗读完不再自动继续听（屋里有点声音就会自己问自己、一直说个不停）；麦克风任何时候点一下都是退出，回到打字 ========== */
var vmode = false, vstate = 'idle', vseq = 0, silentRuns = 0;
function vSet(state, text) {
  vstate = state;
  $('#vMic').className = 'vbtn' + (state === 'listening' ? ' listen' : state === 'speaking' ? ' speak' : state === 'thinking' ? ' think' : '');
  $('#vText').textContent = text;
  $('#vLabel').textContent = state === 'listening' ? '说完自动发送 · 再点一下麦克风就退出语音'
    : state === 'thinking' ? '想一想… · 点一下麦克风退出语音'
    : state === 'speaking' ? '朗读回答… · 点一下麦克风退出语音'
    : '点一下麦克风说一句；点「打字提问」回到打字';
  if (state !== 'listening') $('#vSend').classList.add('hide');
}
function vTap() {
  if (vstate === 'listening' || vstate === 'thinking' || vstate === 'speaking') exitVoice();   // 点一下 = 退出语音对话（不发送）
  else listen();
}
/* 「说完了，发送」：自动检测没停的时候手动结束并发送（只在已经听到声音时出现） */
function vSendTap() {
  if (vstate === 'listening' && Mic.vad && Mic.vad.heard) stopListen();
}
function listen() {
  var my = ++vseq;
  stopStream();
  stopSpeak();
  Mic.onEnd = null; Mic.onTick = null;
  Mic.stop();                                   // 丢掉可能还在路上的上一次录音
  $('#vu2f').style.width = '0%';
  vSet('listening', '我在听，请讲…');
  beep(880, 0.12);
  Mic.start({ auto: true }).then(function () {
    if (my !== vseq || vstate !== 'listening' || !vmode) { Mic.stop(); return; }
    Mic.onEnd = function () { stopListen(); };
    Mic.onTick = function (rms, sec) {
      $('#vu2f').style.width = Math.min(100, Math.round(rms * 500)) + '%';
      $('#vText').textContent = sec > 27 ? '还能说 ' + Math.round(30 - sec) + ' 秒' : (Mic.vad && Mic.vad.heard ? '我在听…' : '我在听，请讲…');
      $('#vSend').classList.toggle('hide', !(Mic.vad && Mic.vad.heard));
    };
  }, function (err) {
    if (my !== vseq || vstate !== 'listening' || !vmode) return;
    vSet('idle', err && err.noaudio ? '麦克风没准备好，点一下麦克风再试' : (err && err.message ? err.message : '麦克风没准备好，点一下再试'));
  });
}
function relisten(msg) {
  // 没听到声音/没听清：不打断对话，稍等一下继续听；连续几次都没声音才停下来等人点
  if (!vmode) return;
  if (silentRuns >= 3) { vSet('idle', '没听到声音，点一下麦克风再说'); return; }
  silentRuns++;
  vSet('listening', msg || '我在听，请讲…');
  setTimeout(function () { if (vmode && vstate === 'listening') listen(); }, 700);
}
function stopListen() {
  var my = vseq;
  Mic.onEnd = null; Mic.onTick = null;
  $('#vu2f').style.width = '0%';
  Mic.stop().then(function (res) {
    if (my !== vseq || vstate !== 'listening' || !vmode) return;
    if (!res || res.silent) { relisten('我在听，请讲…'); return; }
    if (res.dur < 0.5) { relisten('我在听，请讲…'); return; }
    silentRuns = 0;
    vSet('thinking', '听到你了，想一想…');
    transcribe(res.blob, function (text) {
      if (my !== vseq || vstate !== 'thinking' || !vmode) return;
      if (!text) { relisten('没听清，我还在听，请再说一遍'); return; }
      $('#vLast').textContent = '你问：' + text;
      if (!ask(text, { voice: true, done: afterAnswer })) vSet('idle', '点一下麦克风再说');
    });
  });
}
function afterAnswer(a) {
  if (!vmode || vstate === 'idle') return;      // 已经被打断了
  if (!a.content) { vSet('idle', a.error ? '出了点问题：' + a.error + ' · 点一下麦克风再试' : '没收到回答，点一下麦克风再试'); return; }
  vSet('speaking', '在回答 · 点一下可以打断');
  beep(660, 0.1);
  speak(a.content, function () {
    if (!vmode || vstate !== 'speaking') return;
    vSet('idle', '说完了 · 点一下麦克风接着说');   // 不自动继续听：想再说一句再点
  });
}
function exitVoice() {
  vmode = false;
  document.body.classList.remove('vmode');
  vseq++;
  silentRuns = 0;
  if (vstate === 'listening') { Mic.onEnd = null; Mic.stop(); }
  stopStream();
  stopSpeak();
  vstate = 'idle';
  $('#voice').classList.add('hide');
  $('#vSend').classList.add('hide');
  $('#composer').classList.remove('hide');
  $('#btnVoice').textContent = '🎙 语音';
  inp.placeholder = PH;
  scrollBottom();
}

/* ========== 8. 历史对话 ========== */
function showHist() {
  stashCur();
  var h = '', i;
  for (i = 0; i < S.list.length; i++) {
    var c = S.list[i];
    h += '<div class="hrow" onclick="loadConv(\'' + c.id + '\')"><div class="hmain"><div class="ht">' + esc(c.title || '（没写题目）') + '</div><div class="hs">' + fmtTime(c.at) + ' · ' + (c.msgs ? c.msgs.length : 0) + ' 条</div></div>' +
      '<button class="hdel" onclick="delConv(\'' + c.id + '\', event)">×</button></div>';
  }
  $('#histList').innerHTML = h || '<div class="hint">还没有历史对话。</div>';
  $('#hist').classList.remove('hide');
  saveStore();
}
function hideHist() { $('#hist').classList.add('hide'); }
function loadConv(id) {
  stopStream();
  if (vstate === 'listening') { Mic.onEnd = null; Mic.stop(); vstate = 'idle'; }
  stopSpeak();
  stashCur();
  var c = null;
  for (var i = 0; i < S.list.length; i++) if (S.list[i].id === id) { c = S.list.splice(i, 1)[0]; break; }
  if (!c) return;
  S.cur = { id: c.id, title: c.title || '', at: c.at, msgs: c.msgs || [] };
  hideHist();
  renderAll();
  saveStore();
  if (vmode) { silentRuns = 0; vSet('idle', '点一下麦克风说一句'); }
}
function delConv(id, ev) {
  if (ev && ev.stopPropagation) ev.stopPropagation();
  for (var i = 0; i < S.list.length; i++) if (S.list[i].id === id) { S.list.splice(i, 1); break; }
  saveStore();
  showHist();
}
function newChat() {
  stopStream();
  if (vstate === 'listening') { Mic.onEnd = null; Mic.stop(); }
  stopSpeak();
  stashCur();
  S.cur = newConv();
  saveStore();
  hideHist();
  renderAll();
  if (vmode) { $('#vLast').textContent = ''; silentRuns = 0; vSet('idle', '点一下麦克风说一句'); }
}

/* ========== 9. 初始化 ========== */
function init() {
  thread = $('#thread'); inp = $('#inp');
  $('#chkDeep').checked = S.deep;
  $('#chkDeep').onchange = function () { S.deep = this.checked; saveStore(); updateTag(); };
  $('#btnSend').onclick = function () { if (cur) stopStream(); else sendInput(); };
  inp.addEventListener('keydown', function (e) { if (e.keyCode === 13 && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); sendInput(); } });
  inp.addEventListener('input', autosize);
  inp.addEventListener('focus', function () { document.body.classList.add('typing'); setTimeout(function () { scrollBottom(true); }, 350); });
  inp.addEventListener('blur', function () { setTimeout(function () { var a = document.activeElement; if (!a || a.tagName !== 'TEXTAREA') document.body.classList.remove('typing'); }, 100); });
  $('#btnHold').onclick = enterVoice;   // 点一下进入语音对话，再点一下回到打字
  $('#vMic').onclick = vTap;
  $('#vKeyboard').onclick = exitVoice;
  $('#vSend').onclick = vSendTap;
  thread.addEventListener('click', function (e) {
    var t = e.target;
    while (t && t !== thread && !(t.getAttribute && t.getAttribute('data-act'))) t = t.parentNode;
    if (!t || t === thread) return;
    var act = t.getAttribute('data-act'), id = +t.getAttribute('data-id'), i;
    if (act === 'speak') speakMsg(id);
    else if (act === 'retry') {
      var lastUser = null;
      for (i = S.cur.msgs.length - 1; i >= 0; i--) if (S.cur.msgs[i].role === 'user') { lastUser = S.cur.msgs[i]; break; }
      for (i = S.cur.msgs.length - 1; i >= 0; i--) if (S.cur.msgs[i].id === id) { S.cur.msgs.splice(i, 1); break; }
      if (lastUser) { S.cur.msgs.pop(); S.cur.msgs.pop(); }
      renderAll();
      if (lastUser && lastUser.content) ask(lastUser.content);
    }
  });
  renderAll();
}
window.__v = { Mic: Mic, st: function () { return { vm: vmode, vs: vstate, sr: silentRuns }; }, listen: listen, exit: exitVoice, tap: vTap };   // 调试用
window.ask = ask; window.showHist = showHist; window.hideHist = hideHist; window.newChat = newChat; window.toggleVoice = enterVoice;
window.loadConv = loadConv; window.delConv = delConv;
window.__chat = { md: md, compileFn: compileFn, plotSvg: plotSvg, cleanSvg: cleanSvg, speakable: speakable, latex: latex };
if (typeof document !== 'undefined') { init(); }
})();
