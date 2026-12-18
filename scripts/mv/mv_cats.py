import sys; sys.path.insert(0, sys.argv[2])
from mv_conn import connect
con, cur = connect(sys.argv[1])
def q(title, sql):
    cur.execute(sql); print(f"\n### {title}")
    for r in cur: print(" | ".join("" if v is None else str(v) for v in r))
q("GRUPO_DESPESA", "select * from grupo_despesa order by 1")
q("SUBGRUPO_DESPESA", "select cd_subgrupo_despesa, cd_grupo_despesa, ds_subgrupo_despesa from subgrupo_despesa order by 1")
q("ITEM_DESPESA", "select cd_item_despesa, ds_item_despesa, cd_subgrupo_despesa, tp_origem_dados, cd_despesa_rdc85_anexo_ii, cd_despesa_rdc85_anexo_iii, tp_contabilizacao from item_despesa order by 1")
q("TIP_PLANO", "select cd_tip_plano, ds_tip_plano from tip_plano")
q("TIP_PRESTADOR", "select cd_tip_prestador, nm_prestador, tp_tip_prestador from tip_prestador order by 1")
q("GRUPO_PROCEDIMENTO", "select cd_grupo_procedimento, cd_grupo_procedimento_pai, tp_gru_pro, ds_grupo_procedimento from grupo_procedimento order by 1")
q("ESPECIALIDADE", "select cd_especialidade, ds_especialidade, nr_cbos from especialidade order by 1")
q("MOT_DESLIG", "select cd_mot_desligamento, ds_mot_desligamento, tp_desligamento_ans, sn_obito, sn_inadimplencia from mot_deslig order by 1")
q("COMENTARIOS TP_", """select table_name||'.'||column_name, comments from user_col_comments
  where table_name in ('PROCEDIMENTO','GRUPO_PROCEDIMENTO','ITREMESSA_PRESTADOR','REMESSA_PRESTADOR','CONTA_HOSPITALAR','ITCONTA_HOSPITALAR','ITEM_DESPESA','PLANO','PRESTADOR','TIP_PRESTADOR')
  and (column_name like 'TP\\_%' escape '\\' or column_name like 'SN_FATURAR') and comments is not null order by 1""")
