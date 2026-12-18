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
"""

# --------------------------------------------------------------------------- cadastros
ESPECIALIDADES = """
select cd_especialidade cod_especialidade, ds_especialidade nome_especialidade, nr_cbos cbo
  from especialidade"""

PLANOS = """
select p.cd_plano cod_plano, p.ds_plano nome_plano, tp.ds_tip_plano tipo_contratacao,
       p.tp_natureza_juridica natureza_juridica, p.cd_registro_ms registro_ans,
       case when p.cd_grupo_franquia is not null then 'S' else 'N' end tem_coparticipacao
  from plano p left join tip_plano tp on tp.cd_tip_plano = p.cd_tip_plano"""

# nome do contrato NÃO sai: no individual ele é o nome de uma pessoa
CONTRATOS = """
select c.cd_contrato cod_contrato, c.tp_contrato tipo_contrato_origem, c.cd_empresa cod_empresa,
       c.sn_ativo ativo, to_char(c.dt_cadastro,'YYYY-MM-DD') dt_cadastro,
       (select to_char(max(d.dt_desligamento),'YYYY-MM-DD') from desliga_contrato d
         where d.cd_contrato = c.cd_contrato and d.dt_reativacao is null) dt_desligamento
  from contrato c"""

# pares contrato x plano: dos beneficiários (o DBAPS não tem tabela N:N explícita)
PLANO_CONTRATOS = """
select distinct cd_contrato cod_contrato, cd_plano cod_plano from usuario
 where cd_contrato is not null and cd_plano is not null"""

PRESTADORES = """
select p.cd_prestador cod_prestador, p.nm_fantasia nome, tp.nm_prestador tipo_prestador,
       p.tp_credenciamento tipo_credenciamento, p.cd_cnes cnes,
       cl.nm_localidade municipio, cl.cd_uf uf,
       (select min(ep.cd_especialidade) keep (dense_rank first order by
               case when ep.sn_principal = 'S' then 0 else 1 end)
          from especialidade_prestador ep where ep.cd_prestador = p.cd_prestador) cod_especialidade_principal
  from prestador p
  left join tip_prestador tp on tp.cd_tip_prestador = p.cd_tip_prestador
  left join cep_localidades cl on cl.cd_localidade = p.cd_cidade"""

# catálogo inteiro (352 mil linhas, ~30 MB): mais barato que filtrar por lista
PROCEDIMENTOS = """
select p.cd_procedimento cod_procedimento, p.ds_procedimento descricao,
       p.cd_item_despesa cod_grupo_despesa_ans, idp.ds_item_despesa grupo_despesa_ans,
       p.tp_natureza natureza_procedimento, g.cd_grupo_procedimento cod_grupo_procedimento,
       g.ds_grupo_procedimento grupo_procedimento, g.tp_gru_pro tipo_grupo, p.cd_tiss codigo_tuss,
       p.tp_codificacao tabela
  from procedimento p
  left join item_despesa idp on idp.cd_item_despesa = p.cd_item_despesa
  left join grupo_procedimento g on g.cd_grupo_procedimento = p.cd_grupo_procedimento"""

# matrícula sai crua APENAS para o hash; data de nascimento truncada no mês
BENEFICIARIOS = """
select u.cd_matricula matricula, u.tp_sexo sexo, to_char(trunc(u.dt_nascimento,'MM'),'YYYY-MM-DD') dt_nascimento,
       u.cd_plano cod_plano, u.cd_contrato cod_contrato,
       coalesce(u.nm_cidade, c.nm_cidade) municipio, coalesce(u.nm_uf, c.nm_uf) uf,
       to_char(u.dt_cadastro,'YYYY-MM-DD') dt_adesao, u.sn_titular titular,
       d.dt_saida, d.cd_mot_desligamento cod_motivo_saida
  from usuario u
  left join contrato c on c.cd_contrato = u.cd_contrato
  left join (select cd_matricula,
                    to_char(max(dt_desligamento),'YYYY-MM-DD') dt_saida,
                    max(cd_mot_desligamento) keep (dense_rank last order by dt_desligamento) cd_mot_desligamento
               from desligamento where dt_reativacao is null group by cd_matricula) d
         on d.cd_matricula = u.cd_matricula"""

# --------------------------------------------------------------------------- fatos
# Estratégia: (1) lista as FATURAS do período (tabela pequena); (2) puxa as contas de UMA
# fatura por vez, descendo por chave e índice: LOTE(CD_FATURA) -> REMESSA_PRESTADOR(CD_LOTE)
# / CONTA_HOSPITALAR(CD_LOTE) -> itens e equipe pela PK. Nada de filtro em expressão
# (nr_ano||nr_mes) que desliga índice e faz o Oracle varrer 22 milhões de linhas.
# Competência, competência de pagamento e fatura fechada vêm da lista de faturas (Python).
FATURAS = """
select cd_fatura, nr_ano||'-'||nr_mes competencia,
       case when nr_ano_pagto is not null then nr_ano_pagto||'-'||lpad(nr_mes_pagto,2,'0') end competencia_pagamento,
       sn_fechado fatura_fechada
  from fatura
 where nr_ano between :ano_de and :ano_ate"""

EVENTOS_AMB = """
select /*+ leading(l r i e) use_nl(r i e) index(r IND_REM_PREST_LOTE_FK_I) */
       'AMB:'||e.cd_remessa||':'||e.cd_lancamento||':'||e.cd_equipe_medica_lancmto id_item,
       i.cd_usuario matricula, e.cd_prestador cod_prestador, r.cd_prestador cod_estabelecimento,
       i.cd_prestador_solicitante cod_solicitante, i.cd_procedimento cod_procedimento,
       coalesce(i.cd_especialidade, r.cd_especialidade) cod_especialidade,
       to_char(i.dt_realizado,'YYYY-MM-DD') dt_atendimento,
       to_char(l.cd_tipo_atendimento) tipo_atendimento_origem, i.tp_carater_solicitacao carater,
       i.qt_pago qtd, e.vl_conta vl_apresentado, e.vl_pago vl_pago, e.vl_franquia vl_coparticipacao,
       i.nr_guia nr_guia, to_char(r.cd_remessa) nr_conta, i.cd_motivo cod_motivo_glosa,
       i.tp_situacao situacao_auditoria, e.sn_pago repassado,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end cancelado,
       i.tp_beneficiario tipo_beneficiario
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
       to_char(null) cod_solicitante, i.cd_procedimento cod_procedimento, to_char(null) cod_especialidade,
       to_char(i.dt_lancamento,'YYYY-MM-DD') dt_atendimento,
       'H'||c.tp_conta_hospitalar tipo_atendimento_origem, c.tp_carater_internacao carater,
       i.qt_paga qtd, m.vl_conta vl_apresentado, m.vl_pago vl_pago, m.vl_franquia vl_coparticipacao,
       c.nr_guia nr_guia, to_char(c.cd_conta_hospitalar) nr_conta, i.cd_motivo cod_motivo_glosa,
       i.tp_situacao situacao_auditoria, m.sn_pago repassado,
       case when i.dt_usuario_cancelamento is not null then 'S' else 'N' end data_auditoria_preenchida,
       c.tp_beneficiario tipo_beneficiario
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
 where mc.nr_ano = :ano and mc.nr_mes = :mes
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
 where mc.nr_ano = :ano and mc.nr_mes = :mes"""
