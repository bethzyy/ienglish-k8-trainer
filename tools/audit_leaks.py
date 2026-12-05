# -*- coding: utf-8 -*-
# 审计仓库里有没有密钥 / 个人数据（查工作区全部已跟踪文件 + 全部提交历史）
# 用法：python audit_leaks.py [仓库路径]   （默认查本仓库）
import io, re, subprocess, sys, os
sys.stdout.reconfigure(encoding='utf-8')
K8 = r'C:\D\CAIE_tool\MyAIProduct2\ienglish-k8-trainer'
r = sys.argv[1] if len(sys.argv) > 1 else K8
os.chdir(r)
print('审计仓库:', r)

def git(*a):
    return subprocess.run(['git'] + list(a), capture_output=True).stdout.decode('utf-8', 'replace')

# 1) 真实密钥（只取中间片段用于搜索，不打印）
glm = io.open(os.path.join(K8, r'secrets\glm_key.txt'), encoding='utf-8').read().strip()
ali = io.open(os.path.join(K8, r'secrets\dashscope_key.txt'), encoding='utf-8').read()
m = re.search(r'sk-[0-9a-zA-Z]{16,}', ali)
ali = m.group(0) if m else ali.strip()
frags = {'GLM': glm[len(glm)//2-6:len(glm)//2+6], 'DASHSCOPE': ali[len(ali)//2-6:len(ali)//2+6]}
print('== 1. 真实密钥片段（全历史 git grep）')
for n, fr in frags.items():
    out = git('grep', '-l', '-F', fr, '--cached')
    hist = subprocess.run(['git', 'log', '--all', '-p', '-S', fr, '--oneline'], capture_output=True).stdout.decode('utf-8', 'replace')
    print('  %s: 工作区命中=%s  历史命中=%s' % (n, out.strip() or '无', hist.strip() or '无'))

# 2) 通用密钥模式（全历史）
pats = [
    r'sk-[0-9a-zA-Z]{20,}', r'[0-9a-f]{32}\.[A-Za-z0-9]{16}', r'Bearer [A-Za-z0-9._-]{30,}',
    r'AKIA[0-9A-Z]{16}', r'ghp_[A-Za-z0-9]{30,}', r'github_pat_[A-Za-z0-9_]{30,}',
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----', r'(?i)(api[_-]?key|apikey|secret[_-]?key|access[_-]?token)\s*[:=]\s*["\'][A-Za-z0-9._\-]{16,}',
    r'(?i)password\s*[:=]\s*["\'][^"\']{4,}', r'(?i)passwd\s*[:=]\s*["\'][^"\']{4,}', r'(?i)cookie\s*[:=]\s*["\'][^"\']{20,}',
]
print('== 2. 通用密钥模式（全历史 git log -G）')
for p in pats:
    hist = subprocess.run(['git', 'log', '--all', '--oneline', '-G', p], capture_output=True).stdout.decode('utf-8', 'replace').strip()
    hits = git('grep', '-n', '-I', '-E', p).strip()
    if hist or hits:
        print('  /%s/  历史提交=%s' % (p, hist.replace('\n', ' | ') or '无'))
        for line in hits.splitlines()[:12]:
            print('     ' + line[:150])

# 3) 个人数据模式（工作区）
print('== 3. 个人数据模式（工作区）')
personal = [
    ('邮箱', r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'),
    ('中国手机号', r'(?<!\d)1[3-9]\d{9}(?!\d)'),
    ('身份证', r'(?<!\d)[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)'),
    ('WiFi/密码字样', r'(?i)(ssid|wifi.?密码|密码[:：=]|pwd\s*=|账号[:：]|登录密码)'),
    ('本机用户名路径', r'C:\\Users\\[A-Za-z0-9_]+'),
    ('设备/本机用户名', 'will' + 'iamhuang|yi' + 'ngy'),   # 拆开写，免得这个脚本自己命中
    ('内网IP', r'192\.168\.\d+\.\d+'),
    ('MAC地址', r'(?i)([0-9a-f]{2}:){5}[0-9a-f]{2}'),
    ('IMEI/序列号', r'(?i)(imei|serial_?no|序列号)\s*[:=]?\s*[0-9A-Za-z]{6,}'),
    ('学校/姓名线索', r'(学校|中学|小学|班)\s*[:：]?\s*[\u4e00-\u9fa5]{2,10}'),
]
for name, p in personal:
    hits = git('grep', '-n', '-I', '-E', p).strip().splitlines()
    files = sorted(set(h.split(':')[0].replace('"', '') for h in hits))
    print('  %s: %d 处 / %d 个文件' % (name, len(hits), len(files)))
    for f in files[:15]:
        print('     - ' + f)
    if name in ('邮箱', '中国手机号', '身份证', 'WiFi/密码字样', '设备账号名', 'IMEI/序列号'):
        for h in hits[:8]:
            print('       ' + h[:140])

# 4) 提交作者信息
print('== 4. 提交作者')
print(git('log', '--all', '--format=%an <%ae> %s').strip()[:400])
