# -*- coding: utf-8 -*-
"""评分模块自测：python -X utf8 test_scoring.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoring as S

fails = 0


def check(name, cond, info=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> " + str(info)))
    if not cond:
        fails += 1


P = ("My favorite hobby is reading books. Every evening after finishing my homework, "
     "I spend about an hour reading in my room. Books open a new world for me and help me learn a lot. "
     "Last month, I read an interesting book about science. It tells us how plants grow and why the sky is blue.")

r = S.align_reading(P, P)
check("perfect: coverage=1 score=9", r["coverage"] == 1 and r["score"] == 9.0, r)

r = S.align_reading(P, P.replace("Last month, I read an interesting book about science. ", ""))
check("missed sentence: coverage~0.85, deleted words listed",
      0.8 < r["coverage"] < 0.9 and "science" in r["deleted"] and "interesting" in r["deleted"], r)

r = S.align_reading(P, P.replace("favorite", "favorate").replace("homework", "homeworks"))
check("mispronounced word counted as substituted, plural tolerance",
      "favorite" in r["substituted"] and "homework" not in r["missed"], r)

r = S.align_reading("The train leaves at seven thirty and takes two hours.", "The train leaves at 7:30 and takes 2 hours.")
check("number equivalence", r["coverage"] == 1, r)

r = S.align_reading("I'm happy. It's Anna's book. She doesn't know.", "I am happy. It is Anna's book. She does not know.")
check("contractions", r["coverage"] == 1, r)

# 词尾 -ed/-s
r = S.align_reading("Yesterday I walked to the park and watched the birds.", "Yesterday I walk to the park and watch the bird.")
check("suffix tolerance (stem) still matches", r["coverage"] == 1 and r["score"] >= 8, r)

# 停顿
wt = [{"w": "Hello,", "s": 0.0, "e": 0.3}, {"w": "my", "s": 0.5, "e": 0.6}, {"w": "name", "s": 2.0, "e": 2.3},
      {"w": "is", "s": 2.4, "e": 2.5}, {"w": "Anna.", "s": 6.0, "e": 6.3}]
r = S.align_reading("Hello, my name is Anna.", "Hello, my name is Anna.", word_times=wt)
check("pauses: 1 short non-punct + 1 long", r["pauses1"] == 1 and r["pauses3"] == 1, r)
check("wpm from word timestamps", 20 <= r["wpm"] <= 60, r)

# 重复/回读
r = S.align_reading("I like reading books very much.", "I like, I like reading books very much.")
check("repeat detected", r["repeats"] >= 1, r)

# 空识别
r = S.align_reading(P, "")
check("empty transcript -> 0 待加强", r["score"] == 0 and r["coverage"] == 0, r)

# 听后回答（本地）
q = {"keywords": [["school", "gate"], ["at"]]}
r = S.score_qa_local([["school", "gate"], ["7", "seven", "o'clock"]], "At the school gate at seven o'clock.")
check("qa full hit", r["score"] == 2 and r["missing"] == [], r)
r = S.score_qa_local([["school", "gate"], ["7", "seven", "o'clock"]], "At the school gate.")
check("qa partial -> 1", r["score"] == 1 and r["missing"] == ["7"], r)
r = S.score_qa_local([["because", "since"], ["traffic"], ["heavy"]], "The traffic was heavy.")
check("qa partial (because missing) -> 1", r["score"] == 1 and r["missing"] == ["because"], r)
r = S.score_qa_local([["twice"], ["week"]], "Two times a week.")
check("qa 'two times' == twice", r["score"] == 2, r)
r = S.score_qa_local([["scarf"]], "silk scarves")
check("qa plural scarf/scarves", r["score"] == 2, r)

# 转述（本地）
pts = [{"id": 1, "text": "tree planting activity", "alts": ["plant trees"]},
       {"id": 2, "text": "city park", "alts": []},
       {"id": 3, "text": "Saturday morning", "alts": ["on Saturday"]}]
r = S.score_retell_local(pts, "I've got some information about a tree-planting activity.",
                         "I have got some information about a tree planting activity. We will plant trees in the city park on Saturday morning.")
check("retell local: all points + opening", r["opening_hit"] and len(r["hit_ids"]) == 3, r)
r = S.score_retell_local(pts, "I've got some information about a tree-planting activity.", "We will meet at the school gate.")
check("retell local: nothing hit", not r["opening_hit"] and r["hit_ids"] == [], r)

# 档位
check("band", S.band(9, 9) == "优秀" and S.band(6.5, 9) == "良好" and S.band(4.6, 9) == "合格" and S.band(2, 9) == "待加强")

print("\n%d failed" % fails)
sys.exit(1 if fails else 0)
