import zipfile, collections
z = zipfile.ZipFile(r"C:\D\CAIE_tool\Downloads\deepseek_2.10.1_yyb.apk")
abis = collections.defaultdict(list)
tot = 0
for i in z.infolist():
    n = i.filename
    if n.startswith("lib/"):
        abis[n.split("/")[1]].append((n.split("/", 2)[2], i.file_size))
    tot += i.file_size
for a, libs in abis.items():
    print(a, len(libs), "libs,", sum(s for _, s in libs) // 1024, "KB")
    for n, s in sorted(libs, key=lambda x: -x[1])[:40]:
        print("   %-45s %8d KB" % (n, s // 1024))
dex = [i.filename for i in z.infolist() if i.filename.endswith(".dex")]
assets = [i.filename for i in z.infolist() if i.filename.startswith("assets/")]
print("dex:", dex)
print("assets:", len(assets), assets[:25])
print("total uncompressed MB:", tot // 1048576)
