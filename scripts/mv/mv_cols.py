import sys; sys.path.insert(0, sys.argv[2])
from mv_conn import connect
con, cur = connect(sys.argv[1])
T = sys.argv[3].split(",")
for t in T:
    cur.execute("select num_rows from user_tables where table_name=:t", t=t); r = cur.fetchone()
    if not r: print(f"\n## {t}: NAO EXISTE"); continue
    cur.execute("select comments from user_tab_comments where table_name=:t", t=t); cm = cur.fetchone()
    print(f"\n## {t}  ({r[0] or 0:,} linhas)  {(cm[0] or '') if cm else ''}"[:200])
    cur.execute("""select cc.column_name from user_constraints c join user_cons_columns cc on cc.constraint_name=c.constraint_name
                   where c.table_name=:t and c.constraint_type='P' order by cc.position""", t=t)
    print("PK:", ",".join(x[0] for x in cur))
    cur.execute("""select a.column_name, r.table_name from user_constraints c
                   join user_cons_columns a on a.constraint_name=c.constraint_name
                   join user_constraints r on r.constraint_name=c.r_constraint_name
                   where c.table_name=:t and c.constraint_type='R' order by 1""", t=t)
    print("FK:", "; ".join(f"{a}->{b}" for a, b in cur))
    cur.execute("""select c.column_name, c.data_type, c.nullable, c.num_nulls, c.num_distinct, substr(m.comments,1,60)
                   from user_tab_columns c left join user_col_comments m on m.table_name=c.table_name and m.column_name=c.column_name
                   where c.table_name=:t order by c.column_id""", t=t)
    for col, ty, nl, nn, nd, cmt in cur:
        print(f"  {col:30} {ty:9} {nl} nulos={nn} distintos={nd} {cmt or ''}")
