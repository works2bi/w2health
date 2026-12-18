import sys; sys.path.insert(0, sys.argv[2])
from mv_conn import connect
con, cur = connect(sys.argv[1])
cur.execute("""select t.table_name, t.num_rows, to_char(t.last_analyzed,'YYYY-MM-DD'), substr(c.comments,1,70)
 from user_tables t left join user_tab_comments c on c.table_name=t.table_name
 where t.num_rows > 0 order by t.num_rows desc nulls last fetch first 45 rows only""")
for r in cur: print(f"{r[0]:32} {r[1]:>12,} {r[2]}  {r[3] or ''}")
