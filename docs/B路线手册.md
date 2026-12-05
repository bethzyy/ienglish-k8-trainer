# B 路线手册：不刷机，让 iEnglish K8 跑「中考英语听说训练机」

> 备用路线。刷机不成，就靠这条。**2026-11-29 实测跑通**（K8 11:06 显示训练机首页，11:21 文章播放高亮）。
> 本手册每一步都在本机验证过；照着做能从零恢复。最后更新 2026-11-29 12:10。

---

## 0. 一句话原理

iEnglish App 里有一个 **WebView 入口（"在线客服"）**，它去请求 `https://support.tope365.com:8922/...`，而且**忽略 HTTPS 证书错误**。
只要把 K8 的 WiFi 流量引到电脑上的代理，代理对这个域名回一张自签证书，就能把任意网页——也就是训练机——塞给 K8。**不改 K8 系统、不装 App、不破解任何付费授权。**

```
K8 WebView ──WiFi 代理 192.168.31.31:80──▶ k8_hijack.py(电脑)
                                              │ CONNECT support.tope365.com:8922 → 回 200
                                              │ 自签 TLS(CN=support.tope365.com)
                                              │ 内层 GET 任意路径 → 404 回退首页
                                              ▼
                                      训练机 server.py  127.0.0.1:8766
```

**边界（先说清楚）**：
- 只在 **设了代理的那个 WiFi** 下有效；换 WiFi / 换网络要重设。
- 电脑上**两个服务必须开着**（代理 + 训练机），电脑关机 K8 就进不去。
- 能做到：所有走系统代理的 WebView 页面都能劫持。做不到：换桌面、装 App、开机直进（这些要 ADB，属于刷机路线）。
- 不碰 iEnglish 的付费题库/授权（App 本地判定到期、不连服务器，本来也拿不到）。

---

## 1. 文件清单（全部已备份在 `C:\D\CAIE_tool\K8_backup\B路线_备份\`）

| 文件 | 作用 | 运行位置 |
|---|---|---|
| `k8_hijack.py` | 核心代理，单文件，4 个监听（UDP53 DNS / TCP80 代理 / TCP8922 HTTPS / 探测页） | `C:\D\CAIE_tool\k8_hijack.py` |
| `k8_cert.pem` + `k8_key.pem` | 自签证书（CN=support.tope365.com，SAN 含 *.tope365.com / *.ienglish.cn / IP .31） | `C:\D\CAIE_tool\` |
| `config\k8_hijack.txt` | **劫持域名表**（后缀匹配），当前只有 `support.tope365.com` | 运行时读 `%TEMP%\k8_hijack.txt`，每 2s 热加载 |
| `config\k8_mitm.txt` | **只观察不劫持**的域名（转发到真实服务器，响应体存盘），当前 gateway.tope365.com / ienglish.cn / www.ienglish.cn | 运行时读 `%TEMP%\k8_mitm.txt` |
| `english-trainer\` | 训练机全部：`server.py`（0.0.0.0:8766）、`index.html`（Chrome 56 兼容版）、`data.db`（练习记录）、备考资料 | `C:\D\CAIE_tool\MyAIProduct2\english-trainer\` |
| `k8_selftest.py` | 电脑侧自测：模拟 K8 走完整链路 | 随时运行，PASS 才算通 |

> ⚠️ 两个 txt 在 `%TEMP%` 里，清临时文件会丢。恢复时从 `config\` 复制回去（见第 3 步）。

---

## 2. 电脑侧从零恢复（约 10 分钟）

**依赖**：Python 3.13；`faster-whisper 1.2.1`（本机 whisper 识别）、`edge-tts 7.3.1`（服务端真人感配音，**7.2.8 会被 Bing 403**）、`ffmpeg` 在 PATH。
`pip install -U edge-tts faster-whisper`

**① 还原配置**
```powershell
Copy-Item "C:\D\CAIE_tool\K8_backup\B路线_备份\config\*" $env:TEMP -Force
Copy-Item "C:\D\CAIE_tool\K8_backup\B路线_备份\k8_*" "C:\D\CAIE_tool\" -Force
```

**② 启动训练机**（改过 `index.html` 必须重启，页面是启动时读进内存的）
```powershell
Set-Location "C:\D\CAIE_tool\MyAIProduct2\english-trainer"
python -X utf8 -u server.py *> "$env:TEMP\trainer_server.log"
```
自测：浏览器打开 `http://127.0.0.1:8766/` 出首页。

**③ 启动代理**（K8 的生命线）
```powershell
# 先杀旧的——只杀命令行含 k8_hijack.py 的 python，别用 Get-Process python 全杀（会误杀训练机）
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | ? { $_.CommandLine -like '*k8_hijack.py*' } | % { Stop-Process -Id $_.ProcessId -Force }
Set-Location "C:\D\CAIE_tool"
python -X utf8 -u k8_hijack.py *> "$env:TEMP\k8_hijack_run.log"
```

**④ 自测整条链路**
```powershell
python -X utf8 "C:\D\CAIE_tool\K8_backup\B路线_备份\k8_selftest.py"
```
要看到三行：`CONNECT -> 200` / `TLS established` / `inner GET -> 200` + `RESULT: PASS`。
任一行不对 → 看第 6 节排查表。

**⑤ 核对电脑 IP**：`Get-NetIPAddress -AddressFamily IPv4 | ? IPAddress -like '192.168.31.*'`
当前 `192.168.31.31` 是 **DHCP 分配的**——路由器重启后可能变，一变全断。见第 8 节。

---

## 3. K8 侧设置（用户操作，每步拍一张照）

| 步 | 操作 | 拍照确认 |
|---|---|---|
| 1 | 设置 → WLAN → **长按**当前网络 → 修改网络 | 对话框全貌 |
| 2 | 显示高级选项 → IP 设置选 **静态** | 四个地址栏 |
| 3 | 填：IP `192.168.31.250`，网关 `192.168.31.1`，前缀 `24`，DNS1 `192.168.31.31`，DNS2 留空 | — |
| 4 | 代理 → **手动** → 主机名 `192.168.31.31`，端口 `80` | 代理栏 |
| 5 | **重新输入 WiFi 密码**（不输保存不了）→ 保存 | 已连接 |
| 6 | 打开 iEnglish → **在线客服** | 出现训练机首页 |
| 7 | 电脑上看日志有 K8 的请求：`Select-String -Path "$env:TEMP\k8_dns.log" -Pattern '192.168.31.250' \| select -Last 5` | — |

**已知的坑**：
- 切到"静态"时 IP 栏会**预填 192.168.1.128（错的）**，必须手改。
- **绝对不要把电脑的 .31 填进 K8 的 IP 地址**——IP 冲突会让 K8 全网断，表现像"服务器挂了"。
- 单击（非长按）网络只显示 IP/信号，看不到 DNS/网关，要核对只能看电脑日志。
- .250 / .200 实测空闲；.30 / .224 是家里别的设备。

---

## 4. 验收清单

- [ ] `k8_selftest.py` → PASS
- [ ] K8 在线客服 → 训练机首页，按钮能点（不是"加载中…"卡住）
- [ ] 点一篇文章 → 有高亮、有声音（服务端 TTS）
- [ ] 录音按钮 → 待验证（见第 8 节）
- [ ] 电脑日志里能看到 `192.168.31.250` 的 CONNECT 记录

---

## 5. 错误页怎么读（拍**近照**，错误码必须看得清）

| K8 屏幕显示 | 根因 | 处置 |
|---|---|---|
| `ERR_NAME_NOT_RESOLVED` | DNS 问题 | DNS1 没填 .31，或代理的 UDP53 没起来 |
| `ERR_CONNECTION_TIMED_OUT` | 域名解析了但 TCP 不通 | 九成是**电脑 IP 变了**或**代理没在跑**；也可能 K8 填了 .31 造成冲突 |
| `ERR_CONNECTION_REFUSED` | 电脑在、端口没人听 | 代理进程没起（第 2 步 ③） |
| 首页出来但按钮全失灵 / "加载中…"不退 | 页面脚本有 Chrome 56 不认的语法 | 第 7 节清单，`node --check` |
| 页面正常但没声音 | 系统无英文 TTS 语音 | `index.html` 已自动切 `/api/tts`；查 edge-tts 版本 |
| K8 其他 App 也断网 | 代理是全局的，电脑一关全断 | 正常现象；不用时把 K8 代理改回"无" |

---

## 6. 排查顺序（固定）

1. 电脑：两个 python 进程都在？`Get-CimInstance Win32_Process -Filter "Name='python.exe'" | ? { $_.CommandLine -like '*k8_hijack*' -or $_.CommandLine -like '*server.py*' }`
2. 电脑：`k8_selftest.py` PASS？
3. 电脑：IP 还是 .31？
4. 日志：`Get-Content "$env:TEMP\k8_dns.log" -Tail 30`，有没有 .250？
5. 以上都对 → 问题在 K8 设置，回到第 3 节重做（**记得重输 WiFi 密码**）。

---

## 7. Chrome 56 WebView 兼容清单（改 `index.html` 必看）

K8 的 Android System WebView 是 **56.0.2924.87**（2017 年）。以下都是**解析期错误——整个 `<script>` 不执行**，页面表现为"加载中"卡住、所有按钮失效：

| 写法 | 最低版本 | 改成 |
|---|---|---|
| `a?.b` 可选链 | Chrome 80 | `(a && a.b)` / `(window.event && window.event.target)` |
| `a ?? b` 空值合并 | Chrome 80 | `a !== undefined ? a : b` |
| 正则后行断言 `(?<=…)` `(?<!…)` | Chrome 62 | 换成 `match(/[^.!?]+[.!?]+["')\]]*\|[^.!?]+$/g)` 之类 |
| 正则命名组 `(?<name>…)` | Chrome 64 | 用普通分组 |
| `catch {` 无参数 | Chrome 66 | `catch (e) {` |
| `str.replaceAll` | Chrome 85 | `split().join()` |
| `str.padStart/padEnd` | Chrome 57 | 手写补零 |
| `Array.prototype.flat` | Chrome 69 | `reduce` 拼接 |
| `scrollIntoView({behavior:'smooth'})` | 参数被忽略 | `scrollIntoView()` |
| CSS `gap`（flex） | 无效 | 用 margin |
| `MediaRecorder` | 可能没有 | 用 `WavRecorder`（已在页面里，接口相同） |
| `speechSynthesis.getVoices()` 英文声 | 可能为空 | `detectTTS()` → 服务端 `/api/tts` |

**改完必做**：把 `<script>` 抽出来 `node --check`，再 grep 一遍 `?.`、`??`、`(?<`、`padStart`、`replaceAll`、`catch {`。

---

## 8. 服务端 TTS 的坑

- `edge-tts 7.2.8` 报 `WSServerHandshakeError` 403 → `pip install -U edge-tts`（7.3.1）。
- 声音：女 `en-US-AvaNeural`，男 `en-US-ChristopherNeural`，`rate` 用百分比。
- 首次调用 ~10s（含导入），之后 ~1.7s，磁盘缓存（`%TEMP%\trainer_tts_cache`）0s；`index.html` 会预取下一句。
- SAPI 兜底只有女声 `Microsoft Zira Desktop`（中文 Windows 自带），子进程要调 **`powershell`**（5.1），本机 PATH 上没有 pwsh 7。

---

## 9. 操作纪律（血泪）

1. **代理是 K8 的生命线。** 改 `k8_hijack.py` 固定流程：改 → `python -c "import ast;ast.parse(open('k8_hijack.py',encoding='utf-8').read())"` → 杀旧（只杀含 `k8_hijack.py` 的）→ 后台拉起 → 跑 `k8_selftest.py`。**曾经停了忘记重启，K8 断网半小时。**
2. 改 `index.html` 后必须重启训练机（`PAGE` 启动时读）。
3. 不要 `Get-Process python | Stop-Process`，会误杀别的服务。
4. `Set-Content -Encoding utf8` 会加 BOM，Python 报 `U+FEFF`；用 `[IO.File]::WriteAllText(..., UTF8Encoding($false))`。
5. PowerShell 双引号字符串里的**中文弯引号 “ ” 会被当成定界符** → ParserError。含弯引号的替换用 Python 脚本做。
6. 测 HTTPS 别用 `Invoke-WebRequest`（PS 5.1 没有 `-SkipCertificateCheck`），用 `k8_selftest.py`。
7. UDP53 监听必须 `sock.ioctl(socket.SIO_UDP_CONNRESET, False)`，否则一个 ICMP 就让 DNS 线程挂掉。

---

## 10. 加新入口（找更多能劫持的 WebView 页面）

1. K8 上点 iEnglish 各个模块，电脑看 `Get-Content "$env:TEMP\k8_dns.log" -Tail 50`，找 `CONNECT xxx:443` / `GET http://xxx`。
2. 想劫持 → 域名写进 `%TEMP%\k8_hijack.txt`（后缀匹配，2s 生效）；证书 SAN 不含这个域名也没关系——**WebView 忽略证书错误**。
3. 只想看它和服务器说什么（找接口）→ 写进 `%TEMP%\k8_mitm.txt`，响应体落在 `%TEMP%\k8_mitm\`。
4. 注意：**iEnglish App 原生流量不走系统 DNS**（DNS 劫持无效，IP 写死/HTTPDNS），只有代理能截到。
5. 点模块时 App **不发任何 gateway 请求** → 到期判定在本地，别指望改服务器响应解锁。

---

## 11. 已知短板 / 待办

| 短板 | 影响 | 处置 |
|---|---|---|
| 电脑 IP .31 是 DHCP | 路由器重启后可能变 → 全断 | 路由器给电脑 MAC 绑定 .31，或电脑手动设静态 |
| 两个服务不开机自启 | 电脑重启要手动拉 | **按需**（用户：电脑一般不重启，暂不做）；真需要时做成启动文件夹 .cmd |
| 本路线依赖电脑开机 | 电脑关机 K8 就进不去 | 这是备胎路线的固有短板；**刷机成功后训练机装进 K8，不再依赖电脑** |
| 配置在 `%TEMP%` | 清临时文件会丢 | 备份在 `B路线_备份\config`；建议改 `k8_hijack.py` 里的路径常量 |
| 麦克风权限未验证 | 录音题可能用不了 | K8 点红色录音按钮试；备选 `<input type=file accept="audio/*" capture>` |
| 入口只有"在线客服"一个 | 用户找起来绕 | 拍 iEnglish 主页/设置页找更多 WebView 入口（第 10 节） |
| 发音是 AI（edge-tts） | 用户要求"原题不要 AI 发音" | 真题原声不公开；见 D1（官方体验系统录音）/ D2（回忆版入库） |
| 页面未针对 K8 屏适配 | 字号/布局可能偏小 | 待做 |

---

## 12. 相关文件

- 总经验：`C:\D\CAIE_tool\K8_backup\K8刷机经验.md`（第十一章 = 本路线的发现过程）
- 刷机路线（主）：同文件第二、十、十二章；**若刷机成功拿到 ADB，本路线可退役**，但训练机本身照用。
