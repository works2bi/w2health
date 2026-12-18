import sys; sys.path.insert(0, sys.argv[2])
from mv_conn import connect
con, cur = connect(sys.argv[1])
cur.execute("""select table_name, num_rows from user_tables where num_rows>0 and (
  table_name like '%DESLIG%' or table_name like '%ESPECIALIDADE%' or table_name like 'GRUPO_PROC%'
  or table_name like 'TIP%PROC%' or table_name like 'ITEM_DESPESA%' or table_name like 'TIP_PLANO%'
  or table_name like 'HIS%PLANO%' or table_name like 'HIS%USUARIO%' or table_name like 'CLASSE%PROC%'
  or table_name like 'GRUPO_SERVICO%' or table_name like 'TIPO_PROC%' or table_name like 'SUB%GRUPO%'
  or table_name like 'CAPITULO%' or table_name like 'TUSS%' or table_name like 'TIP_PRESTADOR%' or table_name like 'TIPO_PRESTADOR%')
  and table_name not like 'LGB%' and table_name not like '%LOG%' order by 1""")
for r in cur: print(f"{r[0]:40} {r[1]:>10,}")
