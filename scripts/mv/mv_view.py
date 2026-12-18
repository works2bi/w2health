import sys; sys.path.insert(0, sys.argv[2])
from mv_conn import connect
con, cur = connect(sys.argv[1])
for v in sys.argv[3].split(","):
    cur.execute("select text_length from user_views where view_name=:v", v=v); print(f"\n######## {v} len={cur.fetchone()[0]}")
    cur.execute("select text from user_views where view_name=:v", v=v)
    txt = cur.fetchone()[0]; open(f"{sys.argv[2]}/{v}.sql","w",encoding="utf-8").write(txt)
    cur.execute("select column_name from user_tab_columns where table_name=:v order by column_id", v=v)
    print("COLS:", ", ".join(r[0] for r in cur))
