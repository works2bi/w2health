"""De-paras do MV (DBAPS) para a linguagem de negócio do W2Health.

Tudo que é decisão de onboarding fica aqui, não no SQL: muda por cliente sem mexer no
extrator. Revisar com a operadora antes da primeira carga (docs/MAPEAMENTO_MV_DBAPS.md).
"""

# Lançamentos de mensalidade que são CONTRAPRESTAÇÃO (LCTO_MENSALIDADE).
# 1/2001 CPP, 10 CPP sistema anterior, diferenças de reajuste. Fora: coparticipação (já
# abate a despesa), taxas, multa/juros, odontologia, produtos avulsos.
LCTOS_CONTRAPRESTACAO = (1, 2001, 10, 52, 53, 60, 86, 91, 536, 537, 538, 539, 540, 541, 542,
                         2052, 2053, 2060, 2086, 2091)

# Tipo de atendimento: LOTE.CD_TIPO_ATENDIMENTO (ambulatorial) e 'H'+TP_CONTA_HOSPITALAR.
# Valor None = o item NÃO entra no pacote de saúde (vai para o arquivo de fora do escopo).
TIPO_ATENDIMENTO = {
    "1": "consulta",        # CONSULTAS
    "2": "exame",           # SP/SADT
    "10": "exame",          # SP/SADT - solicitação
    "11": "exame",          # SP/SADT - execução
    "3": "internacao",      # solicitação de internação
    "4": "internacao",      # honorário individual (internação)
    "12": "internacao",     # prorrogação de internação
    "6": "terapia",         # radioterapia
    "7": "terapia",         # quimioterapia
    "8": "opme",            # OPME
    "9": "exame",           # REEMBOLSO -> revisar: o canônico não tem "reembolso"
    "5": None,              # odontológico: fora do escopo (receita odonto também fica fora)
    "13": None,             # saúde ocupacional: não é assistencial
    "HC": "cirurgia",       # conta hospitalar cirúrgica
    "HN": "internacao",     # clínica
    "HO": "internacao",     # obstétrica
    "HP": "internacao",     # pediátrica
    "HS": "internacao",     # psiquiátrica
    "HA": "exame",          # ambulatorial em conta hospitalar
    "HI": "internacao",     # não informado
    "H": "internacao",      # conta hospitalar sem tipo (TP_CONTA_HOSPITALAR nulo)
}

TIPO_CONTRATO = {"I": "PF", "E": "Empresarial", "A": "Adesao"}

# Status derivado do item (exibição). Só STATUS_CALCULO entra na sinistralidade.
STATUS_CALCULO = {"liberado", "em_auditoria", "glosado"}


def status_item(cancelado: str, situacao: str | None, fatura_fechada: str | None) -> str:
    if cancelado == "S":
        return "cancelado"
    if situacao in ("GA", "GT"):
        return "glosado"
    if situacao in (None, "NA") or fatura_fechada != "S":
        return "em_auditoria"
    return "liberado"
