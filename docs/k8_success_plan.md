# K8 成功后的动作清单（DA2 一通就按这个走，一次插拔做完备份）

> mtkclient 支持 `multi`：**一次 BROM 会话里跑多条命令**（连接一次、DA 上传一次）。每次新开 `mtk.py` = 用户再插拔一次，所以能合并的都合并。
> 前提：`$env:K8_DA1_NOSCAN=1; $env:K8_DA1_PRINTF_NOOP=1; $env:K8_DA1_WDOG=1`（按最后成功的组合）

## 第 1 次会话：备份（只读，不写 flash）
```powershell
Set-Location "C:\D\CAIE_tool\mtkclient"
$env:K8_DA1_NOSCAN="1"; $env:K8_DA1_PRINTF_NOOP="1"; $env:K8_DA1_WDOG="1"
New-Item -ItemType Directory -Force "C:\D\CAIE_tool\K8_backup\dump" | Out-Null
python -X utf8 -u mtk.py multi "printgpt;gpt C:\D\CAIE_tool\K8_backup\dump\gpt;rl C:\D\CAIE_tool\K8_backup\dump\parts --skip userdata,cache,super" --serialport COM4 --preloader "mtkclient\Loader\Preloader\preloader_rlk6737m_35g_n_tecK8.bin" *> "$env:TEMP\k8_backup.log"
```
- 路径不能有空格（multi 用空格切分）。
- 看日志里 `Read:` 进度估算速度；userdata 之后单独 `r userdata`（几 GB，~1–2 MB/s）。
- 备份完成后核对：`dump\parts\boot.bin`、`lk.bin`、`preloader.bin`、`recovery.bin`、`proinfo.bin`、`nvdata.bin`、`nvram.bin`、`seccfg.bin` 都有且非 0 字节。

## 第 2 次会话：拿 ADB（写 boot，先备份过才做）
1. 电脑：解 `boot.bin`（mtkclient 自带 `Library/Hardware/bootimg.py`? 否则用 AIK / magiskboot）。
2. 改 ramdisk `default.prop`/`prop.default`：`ro.debuggable=1`、`ro.secure=0`、`persist.sys.usb.config=mtp,adb`、`ro.adb.secure=0`；内核 cmdline 若在 boot header 里也加 `androidboot.selinux=permissive`。
3. 回打包 → `w boot boot_patched.bin`（`multi` 不要和备份混在一次）。
4. 开机后 Windows 装 ADB 驱动（Google USB Driver 改 VID 0E8D），`adb devices` 出现 → **目标达成**。
5. 立刻：`adb shell settings put global adb_enabled 1`；`adb shell setprop persist.sys.usb.config mtp,adb`（让后续重启也带 ADB）。

## 失败回退
- `w boot` 写坏 → 再次 BROM `w boot <原 boot.bin>` 恢复（这就是为什么必须先备份）。
- 设备变砖 → `wl dump\parts`（或 rf 整包）。

## 2026-12-01 20:40 里程碑：ADB 已通（run 47，boot_adb3.bin，md5 c8f982f01a0c22e25da69af84494022d）
- 原因与做法见 K8刷机经验.md 21.6~21.8。关键：公钥放 ramdisk 的 /adb_keys（adbd 自己校验，不走弹窗）。
- 连接：adb connect 192.168.31.250:5555；shell 身份 uid 2000；SELinux permissive；verifiedbootstate green。
- 已验证：screencap 截图、input 唤醒/解锁、getprop。iEnglish=com.ReadApp.client，登录 Activity SubLoginActivity。
- 代理 6684 / 训练机 7496 存活，k8_selftest PASS。
- 下一步：D1（K8 内录小程序 + 训练机接入）；需要 root 时在 init.rc 加 service 跑 /data/local/tmp 脚本（shell 可写、permissive 可 setprop）。
- 回退：w boot C:\D\CAIE_tool\K8_backup\dump\parts\boot.bin
