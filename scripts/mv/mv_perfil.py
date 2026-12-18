"""Fase 2: perfil por AGREGADOS (sem coluna de pessoa). Saída: CSV por consulta."""
import sys, csv, time; sys.path.insert(0, sys.argv[2])
from mv_conn import connect
con, cur = connect(sys.argv[1]); out = sys.argv[3]
cur.arraysize = 5000
Q = {
"amb_status": """
select to_char(i.dt_realizado,'YYYY-MM') mes,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end cancelado,
       i.tp_situacao, i.tp_pagcob, l.sn_fechado lote_fechado, f.sn_fechado fatura_fechada,
       case when f.nr_ano_pagto is not null then 'S' else 'N' end tem_mes_pagto,
       i.tp_beneficiario, count(*) n,
       sum(i.qt_cobrado*i.vl_unit_cobrado) cobrado, sum(i.qt_pago*i.vl_unit_pago) pago,
       sum(nvl(i.vl_franquia,0)) copart
  from itremessa_prestador i join remessa_prestador r on r.cd_remessa=i.cd_remessa
  join lote l on l.cd_lote=r.cd_lote join fatura f on f.cd_fatura=l.cd_fatura
 where i.dt_realizado >= date '2024-01-01'
 group by to_char(i.dt_realizado,'YYYY-MM'), case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end,
       i.tp_situacao, i.tp_pagcob, l.sn_fechado, f.sn_fechado,
       case when f.nr_ano_pagto is not null then 'S' else 'N' end, i.tp_beneficiario""",
"hos_status": """
select to_char(i.dt_lancamento,'YYYY-MM') mes,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end cancelado,
       i.tp_situacao, i.tp_pagcob, l.sn_fechado lote_fechado, f.sn_fechado fatura_fechada,
       case when f.nr_ano_pagto is not null then 'S' else 'N' end tem_mes_pagto,
       c.tp_beneficiario, c.tp_conta_hospitalar, count(*) n,
       sum(i.vl_total_cobrado) cobrado, sum(i.vl_pago) pago,
       sum(nvl(i.vl_co_participacao,0)) copart_item, sum(nvl(i.vl_franquia,0)) franquia_item
  from itconta_hospitalar i join conta_hospitalar c on c.cd_conta_hospitalar=i.cd_conta_hospitalar
  join lote l on l.cd_lote=c.cd_lote join fatura f on f.cd_fatura=l.cd_fatura
 where i.dt_lancamento >= date '2024-01-01'
 group by to_char(i.dt_lancamento,'YYYY-MM'), case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end,
       i.tp_situacao, i.tp_pagcob, l.sn_fechado, f.sn_fechado,
       case when f.nr_ano_pagto is not null then 'S' else 'N' end, c.tp_beneficiario, c.tp_conta_hospitalar""",
"amb_atend_x_pagto": """
select to_char(i.dt_realizado,'YYYY-MM') mes_atend, f.nr_ano||'-'||lpad(f.nr_mes,2,'0') mes_fatura,
       f.nr_ano_pagto||'-'||lpad(f.nr_mes_pagto,2,'0') mes_pagto, count(*) n, sum(i.qt_pago*i.vl_unit_pago) pago
  from itremessa_prestador i join remessa_prestador r on r.cd_remessa=i.cd_remessa
  join lote l on l.cd_lote=r.cd_lote join fatura f on f.cd_fatura=l.cd_fatura
 where i.dt_realizado >= date '2024-01-01' and i.dt_usuario_cancelamento is null
 group by to_char(i.dt_realizado,'YYYY-MM'), f.nr_ano||'-'||lpad(f.nr_mes,2,'0'), f.nr_ano_pagto||'-'||lpad(f.nr_mes_pagto,2,'0')""",
"amb_classif": """
select to_char(i.dt_realizado,'YYYY') ano, l.cd_tipo_atendimento, p.cd_item_despesa, p.tp_natureza, g.tp_gru_pro,
       count(*) n, sum(i.qt_pago*i.vl_unit_pago) pago,
       sum(case when i.cd_especialidade is null and r.cd_especialidade is null then 1 else 0 end) sem_esp,
       sum(case when i.cd_prestador is null then 1 else 0 end) sem_prest_item
  from itremessa_prestador i join remessa_prestador r on r.cd_remessa=i.cd_remessa
  join lote l on l.cd_lote=r.cd_lote
  left join procedimento p on p.cd_procedimento=i.cd_procedimento
  left join grupo_procedimento g on g.cd_grupo_procedimento=p.cd_grupo_procedimento
 where i.dt_realizado >= date '2024-01-01' and i.dt_usuario_cancelamento is null
 group by to_char(i.dt_realizado,'YYYY'), l.cd_tipo_atendimento, p.cd_item_despesa, p.tp_natureza, g.tp_gru_pro""",
"hos_classif": """
select to_char(i.dt_lancamento,'YYYY') ano, c.tp_conta_hospitalar, p.cd_item_despesa, p.tp_natureza, g.tp_gru_pro,
       count(*) n, sum(i.vl_pago) pago
  from itconta_hospitalar i join conta_hospitalar c on c.cd_conta_hospitalar=i.cd_conta_hospitalar
  left join procedimento p on p.cd_procedimento=i.cd_procedimento
  left join grupo_procedimento g on g.cd_grupo_procedimento=p.cd_grupo_procedimento
 where i.dt_lancamento >= date '2024-01-01' and i.dt_usuario_cancelamento is null
 group by to_char(i.dt_lancamento,'YYYY'), c.tp_conta_hospitalar, p.cd_item_despesa, p.tp_natureza, g.tp_gru_pro""",
"receita": """
select mu.nr_ano||'-'||lpad(mu.nr_mes,2,'0') mes, it.cd_lcto_mensalidade, mc.tp_receita,
       case when mc.dt_cancelamento is not null then 'S' else 'N' end cancelada,
       count(*) n, count(distinct mu.cd_matricula) vidas, sum(it.vl_lancamento) lancamento, sum(it.vl_receita) receita,
       sum(it.vl_faturamento_antecipado) fat_antecipado, sum(it.vl_prorata) prorata
  from itmens_usuario it join mens_usuario mu on mu.cd_mens_usuario=it.cd_mens_usuario
  join mens_contrato mc on mc.cd_mens_contrato=mu.cd_mens_contrato
 where mu.nr_ano >= '2024'
 group by mu.nr_ano||'-'||lpad(mu.nr_mes,2,'0'), it.cd_lcto_mensalidade, mc.tp_receita,
       case when mc.dt_cancelamento is not null then 'S' else 'N' end""",
"desligamentos": """
select to_char(dt_desligamento,'YYYY-MM') mes, case when dt_reativacao is null then 'N' else 'S' end reativado,
       count(*) n from desligamento where dt_desligamento >= date '2023-01-01'
 group by to_char(dt_desligamento,'YYYY-MM'), case when dt_reativacao is null then 'N' else 'S' end""",
"desliga_multiplos": """
select n_deslig, count(*) benef from (select cd_matricula, count(*) n_deslig from desligamento group by cd_matricula)
 group by n_deslig""",
}
for nome, sql in Q.items():
    t = time.time(); cur.execute(sql); cols = [d[0].lower() for d in cur.description]
    rows = cur.fetchall()
    with open(f"{out}/{nome}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(rows)
    print(f"{nome}: {len(rows)} linhas em {time.time()-t:.0f}s", flush=True)
