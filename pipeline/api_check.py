# -*- coding: utf-8 -*-
"""通过 API 实测几道刚改过的题的判分（走 GLM 纠偏的真实链路）。"""
import json, urllib.request
B = "http://127.0.0.1:8766"
def grade(iid, tr, typ):
    req = urllib.request.Request(B + "/api/grade", data=json.dumps({"type": typ, "item_id": iid, "transcript": tr, "words": [], "duration": 8, "mode": "practice"}).encode(), headers={"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=60))
    return r.get("score"), r.get("k"), r.get("hits"), r.get("missing"), (r.get("llm") or "")
for iid, typ, tr in [
    ("bj2013_qa12", "qa", "He wants to take Russian."),
    ("bj2015_qa14", "qa", "He learned a lot about teamwork."),
    ("bj2013_qa16", "qa", "It is about what players do in the race."),
    ("zt_chongqing_2016_02_qa1", "qa", "Her son Tony is in hospital and she has to take care of him."),
    ("zt_chongqing_2016_02_qa1", "qa", "She looks tired."),
    ("gkqa_rd_30_3", "gkqa", "He practices on the playground near his home."),
    ("gkqa_rd_26_3", "gkqa", "They visited the park last Sunday."),
    ("voa_l1_20_1_qa2", "qa", "No, he doesn't."),
]:
    try:
        print(iid, "|", tr, "=>", grade(iid, tr, typ))
    except Exception as e:
        print(iid, "ERROR", e)
