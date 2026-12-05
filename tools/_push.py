# -*- coding: utf-8 -*-
# 提交仓库并推送（带重试），最后用 ls-remote 确认
import subprocess, sys, time
sys.stdout.reconfigure(encoding='utf-8')
r = r'C:\D\CAIE_tool\MyAIProduct2\ienglish-k8-trainer'
msg = sys.argv[1]

def git(*a, tries=1):
    last = ''
    for i in range(tries):
        p = subprocess.run(['git'] + list(a), cwd=r, capture_output=True)
        out = (p.stdout + p.stderr).decode('utf-8', 'replace').strip()
        if p.returncode == 0:
            return out
        last = out
        time.sleep(8)
    raise SystemExit('FAILED %s\n%s' % (' '.join(a[:2]), last[-300:]))

git('add', '-A')
print(git('commit', '-q', '-m', msg) or 'committed', '|', git('log', '-1', '--format=%h %s')[:80])
print(git('push', 'origin', 'main', tries=10).splitlines()[-1])
remote = git('ls-remote', 'origin', 'main', tries=6).split()[0]
local = git('rev-parse', 'main')
print('remote==local:', remote == local, remote[:7])
