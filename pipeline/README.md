# pipeline/ —— 题库是怎么做出来的（参考用）

这些脚本把公开的听力素材和北京中考听说真题整理成 `content/items.json`，并生成/校对 mp3。**训练机运行不需要它们**，只想装机器的话可以完全忽略这个目录。

- `build_items_*.py`：按题型（听后选择 / 听后回答 / 听后转述 / 短文朗读 / 听后记录）从素材生成题目，用 GLM 出题 + 校验
- `segment_*.py` / `parse_*.py`：切音频、解析真题文本
- `verify_*.py` / `fix_gk_items.py`：校验"空是否在原文里"、存人工修订
- `server.py` / `scoring.py` / `fastwhisper.py`：早期电脑版（机器通过 Wi-Fi 代理访问电脑上的服务），现在逻辑已移植进 `android/src`（TrainerServer / Scoring / Asr），这里只留作对照
- `test_scoring.py` / `test_kw_filter.py`：评分算法的单测

设计说明见 [../docs/DESIGN_v2.md](../docs/DESIGN_v2.md)，题库格式见 [../docs/K8改造指南.md](../docs/K8改造指南.md) 第九节。
