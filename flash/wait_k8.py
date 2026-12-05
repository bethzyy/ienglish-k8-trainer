# 等 K8 进入 preloader(VID_0E8D PID_2000) 或 BROM(PID_0003)，一出现就报告
import sys, time, os, ctypes

VID = "0E8D"
PIDS = {"2000": "Preloader", "0003": "BROM"}
os.chdir(os.environ.get("MTK_DIR", "."))   # mtkclient 所在目录，默认当前目录

import usb.core  # noqa: E402
from usb.backend import libusb1  # noqa: E402
from struct import calcsize  # noqa: E402

bundled = os.path.join("mtkclient", "Windows", "libusb-1.0.dll" if calcsize("P") * 8 == 64 else "libusb32-1.0.dll")
backend = libusb1.get_backend(find_library=lambda x: bundled if os.path.exists(bundled) else os.path.basename(bundled))
if backend is None:
    print("libusb 后端不可用", flush=True); sys.exit(3)

print("等待 K8 插入（不按键）...", flush=True)
t0 = time.time()
dot = 0
while time.time() - t0 < 180:
    try:
        for d in usb.core.find(find_all=True, backend=backend):
            if f"{d.idVendor:04X}" == VID and f"{d.idProduct:04X}" in PIDS:
                pid = f"{d.idProduct:04X}"
                print(f"\n检测到 {PIDS[pid]} (PID {pid}) 第 {time.time()-t0:.1f} 秒", flush=True)
                sys.exit(0 if pid == "2000" else 2)
    except Exception:
        pass
    dot += 1
    if dot % 10 == 0:
        print(f"{time.time()-t0:.0f}s", end=" ", flush=True)
    time.sleep(0.3)
print("\n超时未检测到", flush=True)
sys.exit(1)
