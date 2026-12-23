"""Consultas do extrator MV Soul (schema DBAPS) -> pacote W2Health.

Regras de origem: docs/MAPEAMENTO_MV_DBAPS.md. Princípios:

* Nenhuma coluna de identificação pessoal sai daqui: a matrícula sai crua só para ser
  pseudonimizada no Python ANTES de ir para o disco; nome, CPF, endereço, e-mail e senha
  nunca são selecionados.
* Fatos: despesa POR FATURA (lista de faturas do período, depois uma fatura por vez pelos
  índices de chave); receita e faturamento POR COMPETÊNCIA (índice NR_ANO, NR_MES). Os big numbers
  saem dessas mesmas linhas, no Python: nenhuma consulta extra só para conferência.
* Valor da despesa = linha de pagamento da EQUIPE (ITREMESSA_PRESTADOR_EQUIPE /
  ITCONTA_MED). O item da conta não tem o valor confiável (ver mapeamento, §3).
* Códigos de lançamento de receita e de-paras ficam em config.py, não aqui.
* Todo campo texto sai com substr no tamanho da coluna canônica de destino (backend/app/models):
  descrição longa do MV (TUSS chega a 400) é cortada aqui, nunca estoura a carga.
"""

# --------------------------------------------------------------------------- cadastros
ESPECIALIDADES = """
select cd_especialidade cod_especialidade, substr(ds_especialidade,1,80) nome_especialidade,
       substr(nr_cbos,1,20) cbo
  from especialidade"""

PLANOS = """
select p.cd_plano cod_plano, substr(p.ds_plano,1,80) nome_plano, substr(tp.ds_tip_plano,1,30) tipo_contratacao,
       substr(p.tp_natureza_juridica,1,20) natureza_juridica, substr(p.cd_registro_ms,1,20) registro_ans,
       case when p.cd_grupo_franquia is not null then 'S' else 'N' end tem_coparticipacao
  from plano p left join tip_plano tp on tp.cd_tip_plano = p.cd_tip_plano"""

# nome do contrato NÃO sai: no individual ele é o nome de uma pessoa
CONTRATOS = """
select c.cd_contrato cod_contrato, substr(c.tp_contrato,1,20) tipo_contrato_origem, c.cd_empresa cod_empresa,
       c.sn_ativo ativo, to_char(c.dt_cadastro,'YYYY-MM-DD') dt_cadastro,
       (select to_char(max(d.dt_desligamento),'YYYY-MM-DD') from desliga_contrato d
         where d.cd_contrato = c.cd_contrato and d.dt_reativacao is null) dt_desligamento
  from contrato c"""

# pares contrato x plano: dos beneficiários (o DBAPS não tem tabela N:N explícita)
PLANO_CONTRATOS = """
select distinct cd_contrato cod_contrato, cd_plano cod_plano from usuario
 where cd_contrato is not null and cd_plano is not null"""

PRESTADORES = """
select p.cd_prestador cod_prestador, substr(p.nm_fantasia,1,100) nome, substr(tp.nm_prestador,1,30) tipo_prestador,
       substr(p.tp_credenciamento,1,20) tipo_credenciamento, substr(p.cd_cnes,1,20) cnes,
       substr(cl.nm_localidade,1,80) municipio, substr(cl.cd_uf,1,2) uf,
       (select min(ep.cd_especialidade) keep (dense_rank first order by
               case when ep.sn_principal = 'S' then 0 else 1 end)
          from especialidade_prestador ep where ep.cd_prestador = p.cd_prestador) cod_especialidade_principal
  from prestador p
  left join tip_prestador tp on tp.cd_tip_prestador = p.cd_tip_prestador
  left join cep_localidades cl on cl.cd_localidade = p.cd_cidade"""

# catálogo inteiro (352 mil linhas, ~30 MB): mais barato que filtrar por lista
PROCEDIMENTOS = """
select substr(p.cd_procedimento,1,20) cod_procedimento, substr(p.ds_procedimento,1,120) descricao,
       p.cd_item_despesa cod_grupo_despesa_ans, substr(idp.ds_item_despesa,1,60) grupo_despesa_ans,
       substr(p.tp_natureza,1,20) natureza_procedimento, g.cd_grupo_procedimento cod_grupo_procedimento,
       substr(g.ds_grupo_procedimento,1,60) grupo_procedimento, substr(g.tp_gru_pro,1,20) tipo_grupo,
       substr(p.cd_tiss,1,20) codigo_tuss, substr(p.tp_codificacao,1,20) tabela
  from procedimento p
  left join item_despesa idp on idp.cd_item_despesa = p.cd_item_despesa
  left join grupo_procedimento g on g.cd_grupo_procedimento = p.cd_grupo_procedimento"""

# matrícula sai crua APENAS para o hash; data de nascimento truncada no mês
BENEFICIARIOS = """
select u.cd_matricula matricula, substr(u.tp_sexo,1,1) sexo, to_char(trunc(u.dt_nascimento,'MM'),'YYYY-MM-DD') dt_nascimento,
       u.cd_plano cod_plano, u.cd_contrato cod_contrato,
       substr(coalesce(u.nm_cidade, c.nm_cidade),1,80) municipio, substr(coalesce(u.nm_uf, c.nm_uf),1,2) uf,
       to_char(u.dt_cadastro,'YYYY-MM-DD') dt_adesao, substr(u.sn_titular,1,1) titular,
       -- desligamento ANTERIOR à adesão atual = beneficiário que saiu e voltou: está ativo
       case when d.dt_saida >= trunc(u.dt_cadastro) then to_char(d.dt_saida,'YYYY-MM-DD') end dt_saida,
       case when d.dt_saida >= trunc(u.dt_cadastro) then d.cd_mot_desligamento end cod_motivo_saida
  from usuario u
  left join contrato c on c.cd_contrato = u.cd_contrato
  left join (select cd_matricula,
                    max(dt_desligamento) dt_saida,
                    max(cd_mot_desligamento) keep (dense_rank last order by dt_desligamento) cd_mot_desligamento
               from desligamento where dt_reativacao is null group by cd_matricula) d
         on d.cd_matricula = u.cd_matricula"""

# --------------------------------------------------------------------------- operadora
# A empresa da base que vira o TENANT. MULTI_EMPRESAS_MV_SAUDE (só as empresas que são plano
# de saúde) guarda também senhas, tokens e dados pessoais de representantes: só as colunas de
# identificação da empresa saem daqui, nunca `select *`.
OPERADORAS = """
select me.cd_multi_empresa, substr(me.ds_multi_empresa,1,120) nome, substr(me.ds_razao_social,1,160) razao_social,
       lpad(to_char(me.cd_cgc), 14, '0') cnpj, substr(me.cd_uf,1,2) uf, substr(me.sn_ativo,1,1) ativa,
       substr(to_char(s.nr_ans),1,10) registro_ans, substr(s.tp_operadora,1,10) tipo_operadora,
       substr(s.tp_porte_operadora,1,10) porte
  from dbamv.multi_empresas me
  join dbamv.multi_empresas_mv_saude s on s.cd_multi_empresa = me.cd_multi_empresa
 order by me.cd_multi_empresa"""

# --------------------------------------------------------------------------- fatos
# Estratégia: (1) lista as FATURAS do período (tabela pequena); (2) puxa as contas de UMA
# fatura por vez, descendo por chave e índice: LOTE(CD_FATURA) -> REMESSA_PRESTADOR(CD_LOTE)
# / CONTA_HOSPITALAR(CD_LOTE) -> itens e equipe pela PK. Nada de filtro em expressão
# (nr_ano||nr_mes) que desliga índice e faz o Oracle varrer 22 milhões de linhas.
# Competência, competência de pagamento e fatura fechada vêm da lista de faturas (Python).
# DUAS bases de mês para contas médicas: a da FATURA do prestador (competência) e a da
# APRESENTAÇÃO da conta (REMESSA_PRESTADOR / CONTA_HOSPITALAR.DT_APRESENTACAO; vazia no MV
# em parte do ambulatorial -> usa a da fatura e marca). Relatórios do MV usam uma ou outra.
FATURAS = """
select cd_fatura, nr_ano||'-'||nr_mes competencia,
       case when nr_ano_pagto is not null then nr_ano_pagto||'-'||lpad(nr_mes_pagto,2,'0') end competencia_pagamento,
       substr(sn_fechado,1,1) fatura_fechada,
       to_char(dt_apresentacao,'YYYY-MM') apresentacao_fatura
  from fatura
 where nr_ano between :ano_de and :ano_ate and cd_multi_empresa = :empresa"""

EVENTOS_AMB = """
select /*+ leading(l r i e) use_nl(r i e) index(r IND_REM_PREST_LOTE_FK_I) */
       'AMB:'||e.cd_remessa||':'||e.cd_lancamento||':'||e.cd_equipe_medica_lancmto id_item,
       i.cd_usuario matricula, e.cd_prestador cod_prestador, r.cd_prestador cod_estabelecimento,
       i.cd_prestador_solicitante cod_solicitante, substr(i.cd_procedimento,1,20) cod_procedimento,
       coalesce(i.cd_especialidade, r.cd_especialidade) cod_especialidade,
       to_char(i.dt_realizado,'YYYY-MM-DD') dt_atendimento,
       substr(to_char(l.cd_tipo_atendimento),1,20) tipo_atendimento_origem, substr(i.tp_carater_solicitacao,1,10) carater,
       i.qt_pago qtd, e.vl_conta vl_apresentado, e.vl_pago vl_pago, e.vl_franquia vl_coparticipacao,
       substr(i.nr_guia,1,60) nr_guia, to_char(r.cd_remessa) nr_conta, substr(i.cd_motivo,1,20) cod_motivo_glosa,
       substr(i.tp_situacao,1,10) situacao_auditoria, substr(e.sn_pago,1,1) repassado,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end cancelado,
       substr(i.tp_beneficiario,1,10) tipo_beneficiario,
       to_char(r.dt_apresentacao,'YYYY-MM') apresentacao_conta
  from lote l
  join remessa_prestador r on r.cd_lote = l.cd_lote
  join itremessa_prestador i on i.cd_remessa = r.cd_remessa
  join itremessa_prestador_equipe e on e.cd_remessa = i.cd_remessa and e.cd_lancamento = i.cd_lancamento
 where l.cd_fatura = :fatura"""

# Despesa hospitalar. ITCONTA_HOSPITALAR.VL_PAGO já é total (não multiplicar pela quantidade).
# DT_USUARIO_CANCELAMENTO no hospitalar parece marcar AUDITORIA, não cancelamento (em aberto):
# sai como coluna, nunca como filtro.
EVENTOS_HOS = """
select /*+ leading(l c i m) use_nl(c i m) index(c CONTA_HOSP_LOTE_FK_I) */
       'HOS:'||m.cd_conta_hospitalar||':'||m.cd_lancamento||':'||m.cd_equipe_medica_lancmto id_item,
       c.cd_usuario matricula, m.cd_prestador cod_prestador, c.cd_prestador cod_estabelecimento,
       to_char(null) cod_solicitante, substr(i.cd_procedimento,1,20) cod_procedimento, to_char(null) cod_especialidade,
       to_char(i.dt_lancamento,'YYYY-MM-DD') dt_atendimento,
       substr('H'||c.tp_conta_hospitalar,1,20) tipo_atendimento_origem, substr(c.tp_carater_internacao,1,10) carater,
       i.qt_paga qtd, m.vl_conta vl_apresentado, m.vl_pago vl_pago, m.vl_franquia vl_coparticipacao,
       substr(c.nr_guia,1,60) nr_guia, to_char(c.cd_conta_hospitalar) nr_conta, substr(i.cd_motivo,1,20) cod_motivo_glosa,
       substr(i.tp_situacao,1,10) situacao_auditoria, substr(m.sn_pago,1,1) repassado,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end data_auditoria_preenchida,
       substr(c.tp_beneficiario,1,10) tipo_beneficiario,
       to_char(c.dt_apresentacao,'YYYY-MM') apresentacao_conta
  from lote l
  join conta_hospitalar c on c.cd_lote = l.cd_lote
  join itconta_hospitalar i on i.cd_conta_hospitalar = c.cd_conta_hospitalar
  join itconta_med m on m.cd_conta_hospitalar = i.cd_conta_hospitalar and m.cd_lancamento = i.cd_lancamento
 where l.cd_fatura = :fatura"""

# Receita reconhecida de UMA competência (índice NR_ANO, NR_MES), por contrato x plano, só
# contraprestação. Sinal pelo tipo de operação do lançamento (C crédito, D estorno).
RECEITA = """
select mu.cd_contrato cod_contrato, mu.cd_plano cod_plano,
       count(distinct mu.cd_matricula) qtd_vidas,
       sum(case when lm.tp_operacao = 'D' then -abs(it.vl_lancamento) else it.vl_lancamento end) vl_reconhecido
  from mens_contrato mc
  join mens_usuario mu on mu.cd_mens_contrato = mc.cd_mens_contrato
  join itmens_usuario it on it.cd_mens_usuario = mu.cd_mens_usuario
  join lcto_mensalidade lm on lm.cd_lcto_mensalidade = it.cd_lcto_mensalidade
 where mc.nr_ano = :ano and mc.nr_mes = :mes and mc.cd_multi_empresa = :empresa
   and mc.dt_cancelamento is null and nvl(mc.tp_receita,'M') <> 'C'
   and it.cd_lcto_mensalidade in ({lctos})
 group by mu.cd_contrato, mu.cd_plano"""

# Faturamento emitido de UMA competência: um TÍTULO por linha (MENS_CONTRATO = documento de
# cobrança do contrato), canônico `fatura`. Cancelado (DT_CANCELAMENTO ou TP_RECEITA 'C') vem
# com status 'cancelada': aparece, mas o produto só soma 'emitida'.
FATURAS_EMITIDAS = """
select to_char(mc.cd_mens_contrato) numero_documento, mc.cd_contrato contrato_codigo,
       to_char(mc.dt_emissao,'YYYY-MM-DD') data_emissao, to_char(mc.dt_vencimento,'YYYY-MM-DD') data_vencimento,
       mc.vl_mensalidade valor_bruto,
       case when mc.dt_cancelamento is not null or mc.tp_receita = 'C' then 'cancelada' else 'emitida' end status
  from mens_contrato mc
 where mc.nr_ano = :ano and mc.nr_mes = :mes and mc.cd_multi_empresa = :empresa"""
