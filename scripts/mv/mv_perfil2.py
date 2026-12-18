import sys, csv, time; sys.path.insert(0, sys.argv[2])
from mv_conn import connect
con, cur = connect(sys.argv[1]); out = sys.argv[3]; cur.arraysize = 5000
Q = {
"amb_eqp_fatura": """
select f.nr_ano||'-'||lpad(f.nr_mes,2,'0') mes_fatura, f.sn_fechado fatura_fechada,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end item_cancelado,
       e.tp_situacao, e.sn_pago, e.tp_pagamento, count(*) n,
       sum(e.vl_conta) vl_conta, sum(e.vl_pago) vl_pago, sum(nvl(e.vl_franquia,0)) franquia,
       sum(i.qt_pago*i.vl_unit_pago) item_pago, sum(i.qt_cobrado*i.vl_unit_cobrado) item_cobrado
  from itremessa_prestador_equipe e
  join itremessa_prestador i on i.cd_remessa=e.cd_remessa and i.cd_lancamento=e.cd_lancamento
  join remessa_prestador r on r.cd_remessa=i.cd_remessa join lote l on l.cd_lote=r.cd_lote join fatura f on f.cd_fatura=l.cd_fatura
 where f.nr_ano >= '2024'
 group by f.nr_ano||'-'||lpad(f.nr_mes,2,'0'), f.sn_fechado, case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end,
       e.tp_situacao, e.sn_pago, e.tp_pagamento""",
"hos_fatura": """
select f.nr_ano||'-'||lpad(f.nr_mes,2,'0') mes_fatura, f.sn_fechado fatura_fechada,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end item_cancelado,
       i.tp_situacao, case when m.cd_conta_hospitalar is null then 'N' else 'S' end tem_equipe, m.sn_pago,
       count(*) n, sum(i.qt_paga*i.vl_pago) item_pago, sum(i.vl_total_cobrado) item_cobrado,
       sum(m.vl_conta) eqp_conta, sum(m.vl_pago) eqp_pago, sum(nvl(m.vl_franquia,0)) eqp_franquia,
       sum(nvl(i.vl_franquia,0)) item_franquia
  from itconta_hospitalar i join conta_hospitalar c on c.cd_conta_hospitalar=i.cd_conta_hospitalar
  join lote l on l.cd_lote=c.cd_lote join fatura f on f.cd_fatura=l.cd_fatura
  left join itconta_med m on m.cd_conta_hospitalar=i.cd_conta_hospitalar and m.cd_lancamento=i.cd_lancamento
 where f.nr_ano >= '2024'
 group by f.nr_ano||'-'||lpad(f.nr_mes,2,'0'), f.sn_fechado, case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end,
       i.tp_situacao, case when m.cd_conta_hospitalar is null then 'N' else 'S' end, m.sn_pago""",
}
for nome, sql in Q.items():
    t = time.time(); cur.execute(sql); cols = [d[0].lower() for d in cur.description]; rows = cur.fetchall()
    with open(f"{out}/{nome}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(rows)
    print(f"{nome}: {len(rows)} linhas em {time.time()-t:.0f}s", flush=True)
