# flash/ —— 给 K8 开 ADB 用的东西

K8 出厂没有 ADB、没有开发者选项，USB 插电脑只充电。这里是从 BROM 进机器、只改 boot 的 ramdisk 打开 Wi-Fi ADB + root 需要的全部东西。
**完整步骤、按键时机、环境变量见 [../docs/K8改造指南.md](../docs/K8改造指南.md) 第三节。刷之前先备份分区！**

| 文件 | 是什么 |
|---|---|
| `mtkclient-k8.patch` | 对上游 [bkerler/mtkclient](https://github.com/bkerler/mtkclient)（2026-11-25 的 main，`f591dcf`）的补丁，改了 8 个文件（主要是 DA1 的握手时序）。没有它连不上 K8 |
| `preloader_rlk6737m_35g_n_tecK8.bin` | K8 专用 preloader（MT6737M，hwcode 0x335），`mtk.py --preloader` 用 |
| `bootpatch.py` | 改 boot.img：只改 ramdisk，开 adb over Wi-Fi、关授权弹窗、把你的 adb 公钥写进 `/adb_keys`。`python bootpatch.py 原boot.bin 新boot.bin 你的adbkey.pub` |
| `k8_pl.py` / `wait_k8.py` | 调试时用的小工具：抓 preloader 的 USB 窗口、等设备进 BROM |

```powershell
git clone https://github.com/bkerler/mtkclient.git
cd mtkclient
git apply --ignore-whitespace <仓库>\flash\mtkclient-k8.patch
# 按 mtkclient 要求装好依赖（pip install -r requirements.txt，libusb 驱动）

# 备份（关机 → 按住音量上+下 → 插 USB → 持续按住 10 秒以上进 BROM）
python -X utf8 -u mtk.py --noreconnect --preloader mtkclient\Loader\Preloader\preloader_rlk6737m_35g_n_tecK8.bin multi "gpt dump\gpt;rl dump\parts --skip userdata,cache,super"

# 改 boot 并写回（adbkey.pub 在电脑的 ~/.android/ 下，第一次跑 adb 时生成）
python bootpatch.py dump\parts\boot.bin boot_adb.bin %USERPROFILE%\.android\adbkey.pub
python -X utf8 -u mtk.py --noreconnect --preloader mtkclient\Loader\Preloader\preloader_rlk6737m_35g_n_tecK8.bin multi "w boot boot_adb.bin;r boot dump\verify_boot.bin"
```

环境变量那串（`K8_EMI_ENTRY=0 K8_DA1_NOSCAN=1 ...`）见指南 3.1，少一个都可能连不上。
