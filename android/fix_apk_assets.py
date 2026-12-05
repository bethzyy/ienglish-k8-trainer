# -*- coding: utf-8 -*-
"""Windows 版 aapt2 把 assets 子目录写成反斜杠（assets/web\\app.js），Android 的 AssetManager 找不到。
把这个 APK 里 assets/ 开头的条目名统一成正斜杠，其它条目原样保留（压缩方式不变）。
用法：python fix_apk_assets.py base.apk"""
import os
import sys
import zipfile

src = sys.argv[1]
tmp = src + '.fix'
fixed = 0
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, 'w') as zout:
    for info in zin.infolist():
        name = info.filename.replace('\\', '/')
        if name.startswith('assets/'):
            fixed += 1
        ni = zipfile.ZipInfo(name, date_time=info.date_time)
        ni.compress_type = info.compress_type
        ni.external_attr = info.external_attr
        ni.create_system = info.create_system
        zout.writestr(ni, zin.read(info.filename))
os.replace(tmp, src)
print('fixed asset names: %d' % fixed)
