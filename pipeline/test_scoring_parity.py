# -*- coding: utf-8 -*-
""" scoring.py 与 Java 移植版 Scoring.java 的一致性测试：
生成用例 TSV -> 分别用 Python / Java 跑 -> 逐行比对。"""
import json, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'v2'))
import scoring as S

OUT = os.path.join(os.environ.get('TEMP', '.'), 'k8parity')
os.makedirs(OUT, exist_ok=True)
items = json.load(open(os.path.join(HERE, '..', 'content', 'items.json'), encoding='utf-8'))
random.seed(7)

cases = []  # (kind, arg1, arg2)
for s in ["I'm 22 years old and I've lived here for 3 years.", "He doesn't like Mr. Smith's two cats, does he?",
          "No, I can't. It's 7:30 on May 5th, 2026.", "She went to the park because it was sunny."]:
    cases.append(('norm', s, ''))
reads = [it for it in items if it['type'] == 'read' and it.get('status', 'ready') == 'ready'][:3]
for it in reads:
    words = it['text'].split()
    perfect = ' '.join(words)
    dropped = ' '.join(w for i, w in enumerate(words) if i % 7 != 3)
    wrong = ' '.join(('house' if i % 9 == 4 else w) for i, w in enumerate(words))
    cases.append(('align', it['text'], perfect))
    cases.append(('align', it['text'], dropped))
    cases.append(('align', it['text'], wrong))
    cases.append(('align', it['text'], 'i like i like i like apple and banana'))
qas = [it for it in items if it['type'] == 'qa' and it.get('status', 'ready') == 'ready']
random.shuffle(qas)
for it in qas[:40]:
    kws = json.dumps(it['keywords'], ensure_ascii=False)
    cases.append(('kw', kws, it['ref_answers'][0]))
    cases.append(('kw', kws, ''))
    cases.append(('kw', kws, "i don't know, maybe " + ' '.join(w for w in it['ref_answers'][0].split()[:3])))
    k0 = it['keywords'][0]
    k0 = k0 if isinstance(k0, list) else [k0]
    cases.append(('kw', kws, 'no, i did not ' + k0[0]))
with open(os.path.join(OUT, 'cases.tsv'), 'w', encoding='utf-8') as f:
    for c in cases:
        f.write('\t'.join(x.replace('\t', ' ').replace('\n', ' ') for x in c) + '\n')

def run_py():
    out = []
    for kind, a, b in cases:
        if kind == 'norm':
            out.append(' '.join(S.norm_tokens(a)))
        elif kind == 'align':
            r = S.align_reading(a, b, None, 0)
            out.append('cov=%.3f acc=%.3f wpm=%d p1=%d p3=%d rep=%d score=%.1f missed=%s' % (
                r['coverage'], r['accuracy'], r['wpm'], r['pauses1'], r['pauses3'], r['repeats'], r['score'], '|'.join(r['missed'])))
        else:
            kws = json.loads(a)
            r = S.score_qa_local(kws, b)
            out.append('k=%.2f score=%s hits=%s missing=%s' % (r['k'], r['score'], '|'.join(r['hits']), '|'.join(r['missing'])))
    return out

py = run_py()
with open(os.path.join(OUT, 'py.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(py) + '\n')
java_out = os.path.join(OUT, 'java.txt')
if os.path.exists(java_out):
    jv = open(java_out, encoding='utf-8').read().splitlines()
    bad = 0
    for i, (p, j) in enumerate(zip(py, jv)):
        if p.strip() != j.strip():
            bad += 1
            print('DIFF #%d\n  py: %s\n  jv: %s\n  in: %s' % (i, p, j, cases[i]))
    print('cases=%d diffs=%d' % (len(py), bad))
else:
    print('py side written: %d lines; run Java TestScoring to produce java.txt' % len(py))
