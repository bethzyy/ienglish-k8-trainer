# -*- coding: utf-8 -*-
"""交付前清空测试记录（attempts / exams / wrong），让学生从零开始。用法：python clear_test_data.py [--yes]"""
import os, sqlite3, sys

DB = r"C:\D\CAIE_tool\MyAIProduct2\english-trainer\data_v2.db"
con = sqlite3.connect(DB)
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
print("tables:", [(t, con.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]) for t in tables])
if "--yes" not in sys.argv:
    print("会删除所有练习/模拟考记录和错题本；确认请加 --yes")
    sys.exit(1)
for t in tables:
    n = con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
    con.execute("DELETE FROM %s" % t)
    print("%-9s deleted %d" % (t, n))
con.commit()
con.execute("VACUUM")
con.close()
print("done")
