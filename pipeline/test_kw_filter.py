# -*- coding: utf-8 -*-
"""否定守卫 + 关键词清洗 + 记录题宽松匹配 的小测试。"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import scoring as S
import server  # noqa: E402  (content 加载日志会打一行)
cases = [
    # (keywords, transcript, 期望命中数)
    ([["warm", "sunny"]], "It is warm and sunny.", 1),
    ([["warm", "sunny"]], "It is not warm and sunny.", 0),
    ([["warm", "sunny"]], "It isn't sunny.", 0),
    ([["warm", "sunny"]], "No, it is not warm.", 0),          # No, 在开头不影响后面 not warm
    ([["doesn't like", "dislikes", "hates"]], "He doesn't like it.", 1),   # 关键词自带否定 → 守卫关闭
    ([["No", "no"]], "No, he doesn't have a job.", 1),
    ([["sick", "ill"]], "Because she doesn't want to make her co-workers sick.", 1),  # 否定词离得远，不算否定 sick
    ([["sick", "ill"]], "She is not sick at all.", 0),
    ([["camera", "a camera"]], "He wants to buy a camera.", 1),
    ([["strong", "powerful"]], "They are strong.", 1),
    ([["strong", "powerful"]], "They are not strong.", 0),
    ([["dont", "dont"]], "x", 0),  # 脏数据不崩
    ([["excited"]], "She is not happy, she is excited.", 1),      # 逗号后面的子句不受前面 not 影响
    ([["excited"]], "She isn't happy but she is excited.", 1),    # but 后面的子句不受影响
    ([["well"]], "He is not feeling well.", 0),                  # 否定紧跟
    ([["football"]], "He doesn't like playing football.", 0),    # 隔 2 个实词仍算否定
    ([["sick"]], "Because she doesn't want to make her co-workers sick.", 1),  # 隔 3 个实词不算
    ([["job"]], "I have no job.", 0),
    ([["job", "work"]], "I want a job.", 1),
    ([["8:30", "eight thirty"]], "The class begins at 8:30.", 1),  # 子句切分把 8:30 切开也不影响数字匹配
]
bad = 0
for kws, tr, exp in cases:
    hit, total, hits, missing = S.keyword_hits(kws, tr)
    flag = "OK " if hit == exp else "BAD"
    bad += hit != exp
    print(flag, hit, "/", total, kws, "|", tr, "| missing", missing)

# meaningful_keywords：虚词组 / 问题里已有的组要去掉
mk = [
    ({"question": "Where is the City Hall?", "keywords": [["Park Road"], ["in", "at"]]}, [["Park Road"]]),
    ({"question": "Does Pete have a job?", "keywords": [["No", "no"]]}, [["No", "no"]]),           # 只剩虚词组就保留
    ({"question": "What is the phone number?", "keywords": [["8365-7319", "83657319"]]}, [["8365-7319", "83657319"]]),  # 纯数字组算实词
    ({"question": "What does the boy think of the camp?", "keywords": [["doesn't like", "dislikes"], ["it", "the camp"]]}, [["doesn't like", "dislikes"]]),
    ({"question": "Who will go with the boy?", "keywords": [["mother", "mom"], ["his", "the boy's"]]}, [["mother", "mom"]]),
]
for item, exp in mk:
    got = server.meaningful_keywords(item)
    flag = "OK " if got == exp else "BAD"
    bad += got != exp
    print(flag, got)

# 记录题宽松匹配（直接调 server.grade_record 验证）
item = {"answers": ["driver", "7th", "Nick", "eight"], "table": {"rows": [["Job", {"blank": True, "answer": "driver", "alts": ["taxi driver"]}], ["Dest", {"blank": True, "answer": "7th"}], ["Name", {"blank": True, "answer": "Nick"}], ["Time", {"blank": True, "answer": "eight"}]]}}
for mine, exp in ((["taxi driver", "7th street", "Nick Brown", "8"], 6.0), (["driver", "7th", "Nick", "eight o'clock"], 6.0), (["driver", "7th", "Brown", "eight"], 4.5), (["taxi driver man", "7th", "Nick", "eight"], 4.5)):
    r = server.grade_record(item, mine)
    flag = "OK " if r["score"] == exp else "BAD"
    bad += r["score"] != exp
    print(flag, r["score"], mine)
print("RESULT:", "PASS" if not bad else "FAIL %d" % bad)
