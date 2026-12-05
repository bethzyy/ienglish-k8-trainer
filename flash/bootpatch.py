"""K8 boot.img patcher (Android boot image v0, page 2048, gzip'd newc cpio ramdisk).
usage: python _k8_bootpatch.py <in.bin> <out.bin> [--revert]
Changes (ramdisk only, kernel bytes untouched):
  default.prop: ro.debuggable=1, ro.secure=0, ro.adb.secure=0, persist.sys.usb.config=mtp,adb,
                service.adb.tcp.port=5555
  init.rc: late trigger re-asserting the USB config (after build.prop), adb-over-wifi port,
           and 'mtp' -> 'mtp,adb'
  header cmdline: + androidboot.selinux=permissive
"""
import sys, struct, gzip, zlib, hashlib, io, re
sys.stdout.reconfigure(encoding='utf-8')


def align(n, a):
    return (n + a - 1) // a * a


def parse(img):
    assert img[:8] == b'ANDROID!', img[:8]
    (k_size, k_addr, r_size, r_addr, s_size, s_addr, t_addr, page, hver, osver) = struct.unpack_from('<10I', img, 8)
    hdr = bytearray(img[:page])  # header lives in the first page (2048)
    ko = align(2048, page)
    ro = ko + align(k_size, page)
    so = ro + align(r_size, page)
    return dict(hdr=hdr, page=page, k=img[ko:ko + k_size], rd=img[ro:ro + r_size], second=img[so:so + s_size],
                k_addr=k_addr, r_addr=r_addr, s_addr=s_addr, t_addr=t_addr, hver=hver, osver=osver)


def cpio_list(raw):
    out, off = [], 0
    while off + 110 <= len(raw):
        if raw[off:off + 6] != b'070701':
            break
        h = raw[off:off + 110]
        f = lambda i: int(h[6 + 8 * i:6 + 8 * (i + 1)], 16)
        ino, mode, uid, gid, nlink, mtime, fsize, devmaj, devmin, rdevmaj, rdevmin, nsiz = [f(i) for i in range(12)]
        nm = raw[off + 110:off + 110 + nsiz - 1]
        doff = align(off + 110 + nsiz, 4)
        data = raw[doff:doff + fsize]
        out.append(dict(name=nm, ino=ino, mode=mode, uid=uid, gid=gid, nlink=nlink, mtime=mtime, fsize=fsize,
                        devmaj=devmaj, devmin=devmin, rdevmaj=rdevmaj, rdevmin=rdevmin, data=data))
        if nm == b'TRAILER!!!':
            break
        off = doff + align(fsize, 4)
    return out


def cpio_build(entries):
    out = bytearray()
    for e in entries:
        nm = e['name'] + b'\0'
        data = e['data']
        # stock headers use lowercase hex; 13 fields of 8: ..., namesize, check
        hdr = b'070701' + b''.join(b'%08x' % v for v in (
            e.get('ino', 0), e['mode'], e['uid'], e['gid'], e['nlink'], e['mtime'], len(data),
            e['devmaj'], e['devmin'], e['rdevmaj'], e['rdevmin'], len(nm), 0))  # + check field: 13 x 8 hex
        out += hdr + nm
        out += b'\0' * (align(len(out), 4) - len(out))
        out += data
        out += b'\0' * (align(len(out), 4) - len(out))
    out += b'\0' * (align(len(out), 256) - len(out))  # stock archive (mkbootfs) ends padded to 256
    return bytes(out)


def build(parts, cmdline):
    hdr = bytearray(parts['hdr'])
    rd = parts['rd']
    struct.pack_into('<I', hdr, 8, len(parts['k']))
    struct.pack_into('<I', hdr, 16, len(rd))
    struct.pack_into('<I', hdr, 24, len(parts['second']))
    cl = cmdline.encode() if isinstance(cmdline, str) else cmdline
    assert len(cl) < 512
    hdr[64:64 + 512] = cl.ljust(512, b'\0')
    page = parts['page']
    hdr[576:608] = b'\0' * 32
    img = bytes(hdr).ljust(align(2048, page), b'\0')
    k = parts['k'].ljust(align(len(parts['k']), page), b'\0')
    r = rd.ljust(align(len(rd), page), b'\0')
    s = parts['second'].ljust(align(len(parts['second']), page), b'\0') if parts['second'] else b''
    sha = hashlib.sha1()
    for d in (parts['k'], rd, parts['second']):
        sha.update(d)
        sha.update(struct.pack('<I', len(d)))  # mkbootimg id: kernel+len, ramdisk+len, second+len
    # id[8] is a 32-byte field holding a 20-byte SHA1 (run 44: a 20-byte splice shifted the image by 12)
    img = img[:576] + sha.digest().ljust(32, b'\0') + img[608:]
    return img + k + r + s


def set_prop(txt, key, val):
    lines = txt.split('\n')
    new, seen = [], False
    for l in lines:
        if l.strip().startswith(key + '='):
            new.append(f'{key}={val}')
            seen = True
        else:
            new.append(l)
    if not seen:
        new.insert(0, f'{key}={val}')
    return '\n'.join(new)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    img = open(src, 'rb').read()
    parts = parse(img)
    # round-trip sanity: rebuilding the unmodified image must reproduce it byte for byte
    rt = build(parts, bytes(parts['hdr'][64:576]).rstrip(b'\0'))
    print('round-trip prefix identical:', rt == img[:len(rt)], '(orig has', hex(len(img) - len(rt)), 'more bytes: stock verity-boot signature + zeros)')
    raw = gzip.decompress(parts['rd'])
    ents = cpio_list(raw)
    rt_cpio = cpio_build(ents)
    print('cpio round-trip identical:', rt_cpio == raw, len(raw), len(rt_cpio))
    byname = {e['name'].decode(): e for e in ents}
    for k in ('default.prop', 'init.rc', 'sbin/adbd', 'fstab.mt6735'):
        print(' ', k, 'present' if k in byname else 'MISSING', len(byname[k]['data']) if k in byname else '')
    fst = byname['fstab.mt6735']['data'].decode('utf-8', 'replace')
    print('fstab verify/verity lines:', [l.strip() for l in fst.splitlines() if 'verify' in l or 'verity' in l][:4])
    # ---- default.prop
    dp = byname['default.prop']['data'].decode('utf-8')
    dp2 = set_prop(dp, 'ro.debuggable', '1')
    dp2 = set_prop(dp2, 'ro.secure', '0')
    dp2 = set_prop(dp2, 'ro.adb.secure', '0')
    dp2 = set_prop(dp2, 'persist.sys.usb.config', 'mtp,adb')
    dp2 = set_prop(dp2, 'service.adb.tcp.port', '5555')
    byname['default.prop']['data'] = dp2.encode()
    # ---- init.rc: late re-assert + mtp -> mtp,adb
    rc = byname['init.rc']['data'].decode('utf-8')
    block = ('\n# ---- K8 ADB (added by k8_bootpatch) ----\n'
             'on property:sys.boot_completed=1\n'
             '    setprop persist.sys.usb.config mtp,adb\n'
             '    setprop service.adb.tcp.port 5555\n'
             '\n'
             'on property:sys.usb.config=mtp\n'
             '    setprop sys.usb.config mtp,adb\n')
    assert 'K8 ADB' not in rc
    rc2 = rc.rstrip('\n') + '\n' + block
    byname['init.rc']['data'] = rc2.encode()
    # ---- optional: pre-authorise this PC's ADB key (what "always allow" would write), no dialog needed
    if len(sys.argv) > 3:
        key = open(sys.argv[3]).read().split()[0]
        assert re.fullmatch(r'[A-Za-z0-9+/=]+', key), 'bad key'
        block2 = ('\n# ---- K8 ADB: pre-authorised host key ----\n'
                  'on post-fs-data\n'
                  '    mkdir /data/misc/adb 02750 system system\n'
                  f'    write /data/misc/adb/adb_keys {key}\n'
                  '    chown system system /data/misc/adb/adb_keys\n'
                  '    chmod 0640 /data/misc/adb/adb_keys\n'
                  '    restorecon /data/misc/adb/adb_keys\n')
        byname['init.rc']['data'] = (rc2 + block2).encode()
        # belt and braces: adbd also accepts keys from its ADB_VENDOR_KEYS environment (init exports are inherited)
        block3 = ('\n# ---- K8 ADB: same key via adbd environment (fallback) ----\n'
                  'on early-init\n'
                  f'    export ADB_VENDOR_KEYS {key}\n')
        byname['init.rc']['data'] = (rc2 + block2 + block3).encode()
        print('init.rc: adb_keys pre-authorisation + ADB_VENDOR_KEYS fallback added (key len', len(key), ')')
    new_raw = cpio_build(ents)
    if len(sys.argv) > 3:
        # adbd (Android 7.0 adb_auth_client.cpp) verifies host signatures itself against /adb_keys and
        # /data/misc/adb/adb_keys (2048-bit keys only). /adb_keys in the ramdisk is the official vendor-key
        # hook; the stock init.rc already runs "restorecon /adb_keys". No framework, no dialog, no /data.
        key = open(sys.argv[3]).read().split()[0]
        trailer = next(i for i, e in enumerate(ents) if e['name'] == b'TRAILER!!!')
        ents.insert(trailer, dict(name=b'adb_keys', ino=0, mode=0o100644, uid=0, gid=0, nlink=1, mtime=0,
                                  devmaj=0, devmin=0, rdevmaj=0, rdevmin=0, data=(key + '\n').encode()))
        new_raw = cpio_build(ents)
        print('ramdisk: /adb_keys added (mode 0644, key len', len(key), ')')
    # gzip like the stock image: header 1f 8b 08 00 mtime=0 XFL=0 OS=0 (as in the original), deflate
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    body = co.compress(new_raw) + co.flush()
    new_rd = b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x00' + body + struct.pack('<II', zlib.crc32(new_raw) & 0xffffffff, len(new_raw) & 0xffffffff)
    print(f'ramdisk: {len(parts["rd"])} -> {len(new_rd)} bytes (gzip), cpio {len(raw)} -> {len(new_raw)}')
    assert gzip.decompress(new_rd) == new_raw
    cmd = bytes(parts['hdr'][64:576]).rstrip(b'\0').decode()
    cmd2 = cmd + ' androidboot.selinux=permissive'
    parts2 = dict(parts)
    parts2['rd'] = new_rd
    out = build(parts2, cmd2)
    open(dst, 'wb').write(out)
    print(f'written {dst}: {len(out)} bytes (partition 0x1000000 = {0x1000000}); cmdline: {cmd2}')
    # verify the result re-parses and the kernel is untouched
    p2 = parse(out)
    assert p2['k'] == parts['k'], 'kernel changed'
    e2 = {e['name'].decode(): e['data'].decode('utf-8', 'replace') for e in cpio_list(gzip.decompress(p2['rd'])) if e['name'] in (b'default.prop', b'init.rc')}
    print('--- new default.prop (adb lines):')
    for l in e2['default.prop'].splitlines():
        if re.search(r'debuggable|secure|usb\.config|tcp\.port', l):
            print('   ', l)
    print('--- init.rc tail:')
    print('\n'.join('    ' + l for l in e2['init.rc'].splitlines()[-9:]))
    print('md5 in', hashlib.md5(img).hexdigest(), 'out', hashlib.md5(out).hexdigest())


if __name__ == '__main__':
    main()
