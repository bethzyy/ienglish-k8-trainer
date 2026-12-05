# -*- coding: utf-8 -*-
"""人工修订真题题目（整体自检后）。用法：python fix_zt_items.py
1) 音频不可靠的素材（自检发现录音和原文对不上 / 只有半句）→ 题目打 review
2) 选项里的 "He/She" 改成学生看得懂的说法
3) 听后回答的关键词组补同义说法
4) 重新切过音频、文件名没变的素材 → 题目暂时 hold（学习机缓存会放旧录音），app 重载后用 --release 解除
"""
import os, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZT = os.path.join(ROOT, "content", "items_zt.json")
VOA = os.path.join(ROOT, "content", "items_voa.json")
AST = os.path.join(ROOT, "content", "assets_zt.json")

BAD_ASSETS = {
    "zt_hangzhou_2014_01": "录音后半句听不清（两遍转写都不一样：south region / U.S. Department of Education），题目不可靠",
    "zt_jiangxi_2014_10": "只有半句（4 秒的 VAD 碎片），不是完整题材料",
    "zt_chongqing_2014_01": "长独白的结尾一句（Thank you … Mr. Chairman），不是完整题材料",
}
HOLD_ASSETS = ["zt_shanghai_2015_", "zt_chongqing_2016_"]  # 重新切过音频，等 app 重载（URL 带 ?v=）后再放出来

OPTION_FIX = {
    "zt_hangzhou_2016_04_ch1": ["Because the speaker is often late", "Because the speaker is waiting for someone", "Because the speaker wants to enjoy life"],
    "zt_jiangxi_2014_02_ch2": ["The speaker doesn't like movies.", "The speaker is not feeling well.", "The speaker has to study for an exam."],
    "zt_shanghai_2015_06_ch2": ["The second speaker will come to the party a little late.", "The second speaker will be on time for the party.", "The second speaker doesn't want to go to the party."],
    "voa_l2_05_3_ch2": ["Because the speaker missed the plane.", "Because the vacation was too expensive.", "Because the speaker destroyed the Travel Max 2000."],
}
KEYWORD_FIX = {
    "zt_hangzhou_2014_02_qa2": [["show", "tell"], ["where it is", "the place", "on the map", "the way", "how to get there", "the address"]],
}
REVIEW_IDS = {"voa_l2_05_3_ch2": "选项内容怪异（VOA 喜剧段子，学生看了会糊涂）"}


def main():
    release = "--release" in sys.argv
    n = {"bad": 0, "opt": 0, "kw": 0, "hold": 0, "release": 0}
    for path in (ZT, VOA):
        items = json.load(open(path, encoding="utf-8"))
        for it in items:
            iid = it["id"]
            aid = it.get("asset", "")
            if aid in BAD_ASSETS:
                it["status"] = "review"
                it["review_reason"] = BAD_ASSETS[aid]
                n["bad"] += 1
            if aid.startswith(tuple(HOLD_ASSETS)):
                if release and it.get("status") == "hold":
                    it["status"] = "ready"
                    n["release"] += 1
                elif not release and it.get("status") == "ready":
                    it["status"] = "hold"
                    it["review_reason"] = "音频重新切过，等 app 重载后再放出"
                    n["hold"] += 1
            if iid in OPTION_FIX:
                it["options"] = OPTION_FIX[iid]
                n["opt"] += 1
            if iid in KEYWORD_FIX:
                it["keywords"] = KEYWORD_FIX[iid]
                n["kw"] += 1
            if iid in REVIEW_IDS:
                it["status"] = "review"
                it["review_reason"] = REVIEW_IDS[iid]
        json.dump(items, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    assets = json.load(open(AST, encoding="utf-8"))
    for a in assets:
        if a["id"] in BAD_ASSETS:
            a["status"] = "bad"
            a["note"] = BAD_ASSETS[a["id"]]
    json.dump(assets, open(AST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("fixed:", n)


if __name__ == "__main__":
    main()
