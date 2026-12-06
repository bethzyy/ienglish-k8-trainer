# iEnglish K8 → 中考英语听说训练机 + AI 学习助手

把一台闲置的 **iEnglish K8 学习机**（MT6737M，Android 7.0，1 GB 内存，开机必须登录、没有浏览器、没有 ADB 的封闭机器）改造成一台**独立运行**的「中考英语听说训练机」+「AI 学习助手」。
全部打成一个 125 MB 的 APK：内嵌 HTTP 服务、网页、题库、528 段音频、离线语音模型，开机直进，不依赖电脑。

| 首页 · 中考专区 | 首页 · 高考专区 | AI 学习助手 | 语音对话 | 查一查 · 学科 | 首页 · 查一查 / 百度地图 |
|---|---|---|---|---|---|
| <img src="docs/images/home.png" width="160"> | <img src="docs/images/home_gaokao.png" width="160"> | <img src="docs/images/assistant.png" width="160"> | <img src="docs/images/voice.png" width="160"> | <img src="docs/images/lookup.png" width="160"> | <img src="docs/images/home_lookup.png" width="160"> |

## 它能做什么

**首页按学段分专区**：顶部一键切换「中考 · 初三」/「高考 · 高中」，各自只放自己学段的题型、模拟考和分值说明，不再混在一起；错题本、学习报告、AI 助手、查一查、百度地图是通用的。

**听说训练机**（按北京中考听说机考的流程和题型）
- 听后选择、听后回答、听后转述、短文朗读、听后记录、模拟考（中考 40 分制 / 高考 50 分制）
- 语音识别：离线 Vosk（断网也能用）+ 在线 qwen3-asr
- 评分：本地关键词算法 + GLM 纠偏，**宁可多给分、不错判**
- 练习记录、错题本、成绩单、朗读、亮度调节

**AI 学习助手**（智谱 GLM，默认走免费模型）
- 麦克风只管输入：点一下说话，说完自动停，转成文字放进输入框，由学生点「发送」（不朗读、不自动发问）
- 右上角「🔊 朗读」开关只管输出：开着，回答写完自动读出来（口语化的短回答）；关着，只有文字。两个开关互不影响，每条回答下面的「🔊 朗读」随时可以手动点
- 流式回答，Markdown / LaTeX 公式，画函数图像和几何图，朗读，历史对话
- 什么都能问：课本题、地理历史、生活常识都当成"涨知识"来答，只有不适合未成年人的内容才拒

**查一查 + 百度地图**（给孩子用的"白名单浏览器"，不设密码）
- 一个输入框四个按钮：英语单词（有道词典手机版：音标、释义、例句，页面只有 30 KB，真机 1 秒出结果）、语文 · 古诗文（百度汉语：拼音、释义、出处、译文）、学科知识（百度搜索 + 百科，真机 4–7 秒）、地图查地点（百度地图）；比问 AI 快
- 输入框旁边有 🎤：点一下说英语单词或中文词语都行（在线识别，中英文自动认），说完自动变成文字，再点按钮去查
- 查学科知识前可以先点学科（数学 / 物理 / 化学 / 生物 / 地理 / 历史 / 道法）：百度会自动给该学科的百科卡、公式卡（"压力"不点学科出来的是普通词典卡，点了物理出来的是物理术语卡）
- Java 层按域名放行：只开有道词典、百度搜索、百科、知道、经验、汉语、地图这几个站点，搜索结果里跳到别的网站一律拦下并退回，贴吧/百家号/视频/地图 App 下载页都不开；非 http 的唤起 App 链接直接吞掉
- 跳转链接（`/link?url=`）302 到别的网站的情况用 `doUpdateVisitedHistory` 兜底
- 百度页面开在第二个 WebView 里：按返回键先把训练机露出来，再慢慢卸载那个 2.5 MB 的页面（在同一个 WebView 里退回去要卡 5 秒，像返回键失灵）；左侧还常驻一个「返回」页签。百度页面自带的统计 / 广告 / "打开 App"推广脚本直接拦掉

**系统层面**
- 开机直进训练机，不出现 iEnglish 的登录页：这台 ROM 开机把"排在最前面的"桌面组件设成默认桌面（iEnglish 排第一，设 priority、set-home-activity 都没用），所以用 `pm disable` 禁掉 iEnglish 的桌面入口和没用的 Launcher3，训练机成了唯一的桌面（状态重启后保留）；BootReceiver 仍留着兜底
- 首页一键打开 iEnglish 原系统：会先临时解禁它的桌面入口再启动，回到训练机后再禁回去（只要没禁成功，每次回到训练机都会再试一次）；原系统里还浮一个「← 回训练机」按钮（无障碍服务；这台机器的 HOME 键被 ROM 禁掉了）
- 键盘弹出/收起、导航栏赖着不走的坑都处理过了

## 含金量在哪

| 难点 | 怎么解决的 |
|---|---|
| **K8 没有 ADB、没有公开刷机教程** | 给 mtkclient 打补丁（`flash/mtkclient-k8.patch`）+ K8 专用 preloader，从 BROM 进机器；只改 boot 的 ramdisk 开 Wi-Fi ADB 和 root，内核不动、可回退。`flash/bootpatch.py` 一条命令 |
| **没有 Gradle 环境** | `android/build.ps1` 一条链：aapt2 → javac → d8 → zipalign → apksigner，顺手修了 Windows 版 aapt2 把 assets 路径写成反斜杠的 bug |
| **WebView 只有 Chrome 56（ES5）** | 没有 let/const/箭头函数/Promise/fetch，照样做出流式对话、能量 VAD、LaTeX、画图 |
| **封闭机器的 UI 适配** | 键盘、导航栏、锁屏、无 HOME 键——每一项都踩过并写进了指南 |
| **评分不能错判** | 关键词命中带否定守卫（not/n't 后的关键词不算）、近音词归一、所有格/复数处理，再让 LLM 复核兜底 |

## 快速开始

前提：Windows + Python 3，学习机已经能 `adb connect`（还没有？先看 [docs/K8改造指南.md](docs/K8改造指南.md) 第三节，开 ADB 只需刷一次）。

```powershell
git clone https://github.com/bethzyy/ienglish-k8-trainer.git
cd ienglish-k8-trainer
Set-ExecutionPolicy Bypass -Scope Process     # 允许跑本仓库的脚本

tools\fetch_toolchain.ps1        # 下载 JDK17 / build-tools / android.jar / adb / Vosk 模型（约 380 MB，一次就好）

# 放密钥（各一行，只放 key；目录已 gitignore，不会提交）
#   secrets\glm_key.txt        智谱 GLM：https://open.bigmodel.cn   （评分纠偏 + AI 助手）
#   secrets\dashscope_key.txt  阿里 DashScope：https://dashscope.aliyun.com （在线语音识别，可不用）

tools\install.ps1 -Ip 192.168.31.250   # 打包 + 装机 + 必做设置，一步到位（约 5 分钟；改了代码加 -Build）
```

`install.ps1` 会自动做装完必做的事：悬浮窗权限、设成默认桌面并禁掉 iEnglish 的桌面入口（开机不再出登录页）、开启无障碍服务（浮按钮的本体）。这台机器的无线 adb 传整包会断（adbd 碰到某些字节就卡死），整包装不上时脚本会自动改成分块 base64 传、逐块校验、机器上拼回再装（约 10 分钟，不用动机器）。

## 目录结构

```
web/         网页：index.html app.js style.css（训练机）  chat.html chat.js（AI 助手）  assistant_prompt.txt
content/     题库 items.json papers.json + audio/（528 个 mp3）
android/     Java 源码、AndroidManifest、res、Vosk/JNA AAR、prepare_assets.ps1、build.ps1
tools/       fetch_toolchain.ps1  install.ps1  devtools.ps1（网页远程调试）  k8sh.ps1（root 命令）
flash/       开 ADB：mtkclient 补丁、K8 preloader、bootpatch.py
pipeline/    题库制作脚本、早期电脑版 server.py（参考）
docs/        改造指南、完整踩坑记录、设计文档、刷机手册、截图
secrets/     你的密钥（gitignore）
```

## 怎么改

- **改题库**：`content/items.json`（题目）+ `papers.json`（模拟考组卷）+ `content/audio/*.mp3`。格式见指南第九节。
- **改页面 / 提示词**：直接改 `web/` 下的文件。
- **热更新（不用重新打包）**：推到机器的覆盖目录，重启 App 生效：
  `adb push web\chat.js /sdcard/Android/data/com.k8trainer.app/files/k8_override/web/`
- **换模型**：环境变量 `GLM_MODEL` / `GLM_FREE_MODEL` / `ASR_MODEL`，打包时写进 `k8_config.json`。
- **重新打包**：`android\prepare_assets.ps1` → `android\build.ps1` → `adb install -r .work\out\k8-trainer.apk`（换电脑打包 = 换签名，要先卸载旧版）。

## 文档

- [K8 改造指南](docs/K8改造指南.md)——给其他 K8 持有者：怎么开 ADB、怎么装、原理是什么、52 条坑清单
- [完整踩坑记录](docs/K8刷机经验_完整记录.md)——700 多行全过程，失败实验都在
- [设计文档](docs/DESIGN_v2.md)、[北京中考听口真题](docs/北京中考听口真题2025-2026.md)、[备考资料](docs/北京中考听口备考资料.md)

## 已知限制

- 只在这台 K8（固件 `LF808.NO.V20.24.RC-V36.8735BD`，2020-08 构建）上验证过；其他批次未测。
- 刷 boot 有风险，务必先备份分区；不改系统分区，写回原 boot 即可回退。
- AI 评分仅供参考，正式成绩以考试系统为准。
- 密钥打在 APK 里，别把带密钥的 APK 发给别人。

## 免责声明

本项目仅供学习和个人使用，请勿用于商业用途或绕过任何付费授权。刷机有风险，一切操作后果自负。

## License

[MIT](LICENSE)。第三方：Vosk（Apache-2.0）、JNA（Apache-2.0 / LGPL）、Vosk 模型（Apache-2.0）。
