"""Coparticipação por ITEM e por GUIA — precedência e base financeira única (Coparticipação V1).

O W2Health não calcula coparticipação: recebe o valor já apurado pela origem, no item
(`eventos_assistenciais.valor_coparticipacao`) e/ou na guia (`coparticipacoes_guia`). Este
módulo decide, por guia, qual dos dois é a fonte analítica — e é o ÚNICO lugar onde isso
acontece. Toda consulta de despesa líquida usa a CTE `ev` daqui (Gold, investigação,
completude, reconciliações), então cabeçalho e itens nunca são somados como fatos
independentes.

Guia = (tenant, conexão de origem, `numero_guia`). Item "informado" = granularidade `item`,
ou sem granularidade declarada e valor ≠ 0 (linhas anteriores à V1).

| situação | itens informados | soma itens (S) × guia (H) | fonte consolidada | detalhe por item |
|---|---|---|---|---|
| sem guia | qualquer | — | itens | itens |
| `reconciliada` | todos | S = H (± R$ 0,01) | itens | itens |
| `parcial` | alguns | S entre 0 e H | H (itens + diferença) | itens informados |
| `guia` | nenhum | — | H | nenhum |
| `divergente` | todos, ou S fora de [0, H] | S ≠ H | H | nenhum (zerado) |
| `sem_itens` | guia sem item carregado | — | H | nenhum |

A diferença entre o consolidado e o detalhado (H, ou H − S na parcial) vira uma linha
financeira da guia SEM procedimento/prestador (`linha_guia`), com beneficiário, contrato,
plano e região só quando forem únicos entre os itens da guia. Ela entra no total, no
contrato, no plano, no beneficiário e na faixa etária; nunca num procedimento.
"""

from __future__ import annotations

from dataclasses import dataclass

TOL = 0.01

SEM_GUIA, RECONCILIADA, PARCIAL, SO_GUIA, DIVERGENTE, SEM_ITENS = (
    "sem_guia", "reconciliada", "parcial", "guia", "divergente", "sem_itens")
#: situações em que o valor dos itens NÃO é usado (nem no detalhe)
ITENS_DESCARTADOS = (SO_GUIA, DIVERGENTE, SEM_ITENS)

#: item com coparticipação apurada no próprio item
_INF = ("(e.granularidade_coparticipacao = 'item' OR (e.granularidade_coparticipacao IS NULL "
        "AND e.valor_coparticipacao <> 0))")
#: chave de guia comparável por hash (a conexão é nula no gerador sintético)
_FONTE = "COALESCE({a}.source_connection_id, -1)"


def classificar(n_itens: int, n_informados: int, soma_itens: float, cabecalho: float | None) -> str:
    """Espelho Python da regra SQL (usado pela Data Quality e pelos testes)."""
    if cabecalho is None:
        return SEM_GUIA
    if n_itens == 0:
        return SEM_ITENS
    if n_informados == 0:
        return SO_GUIA
    if n_informados == n_itens:
        return RECONCILIADA if abs(soma_itens - cabecalho) <= TOL else DIVERGENTE
    lo, hi = min(0.0, cabecalho), max(0.0, cabecalho)
    return PARCIAL if lo - TOL <= soma_itens <= hi + TOL else DIVERGENTE


@dataclass(frozen=True)
class EfeitoGuia:
    """Quanto da guia é consolidado, detalhado por item e sem item."""

    situacao: str
    consolidado: float
    detalhado: float
    sem_item: float


def efeito(n_itens: int, n_informados: int, soma_itens: float, cabecalho: float | None) -> EfeitoGuia:
    s = classificar(n_itens, n_informados, soma_itens, cabecalho)
    if s in (SEM_GUIA, RECONCILIADA):
        return EfeitoGuia(s, soma_itens, soma_itens, 0.0)
    if s == PARCIAL:
        return EfeitoGuia(s, cabecalho, soma_itens, cabecalho - soma_itens)
    return EfeitoGuia(s, cabecalho, 0.0, cabecalho)


def _unico(col: str) -> str:
    """Valor da guia só quando todos os itens têm o MESMO valor não nulo."""
    return (f"CASE WHEN SUM(n_{col}) = SUM(n) AND MIN({col}_min) = MAX({col}_max) "
            f"THEN MIN({col}_min) END AS {col}")


def cte_eventos(p: str = "tenant") -> str:
    """CTEs `cop_h, cop_i, cop_g, cop_r, ev` para o tenant do parâmetro `:p`.

    `ev` tem as colunas de `eventos_assistenciais` usadas pela análise, com
    `valor_coparticipacao` já pela precedência, mais as linhas da guia (`id` nulo,
    `linha_guia` verdadeiro, valores assistenciais zero). Conte eventos com `COUNT(e.id)`.
    Sem nenhuma coparticipação de guia no tenant, `ev` = eventos, linha a linha.
    """
    fe, fh, fg = _FONTE.format(a="e"), "h.fonte", "g.fonte"
    dims = ("id_beneficiario", "id_contrato", "id_plano", "id_regiao")
    agg_i = ", ".join(f"COUNT(e.{d}) AS n_{d}, MIN(e.{d}) AS {d}_min, MAX(e.{d}) AS {d}_max"
                      for d in dims)
    return f"""
cop_h AS (
    SELECT COALESCE(source_connection_id, -1) AS fonte, numero_guia, competencia,
           SUM(valor_coparticipacao) AS v
    FROM coparticipacoes_guia WHERE tenant_id = :{p}
    GROUP BY 1, 2, 3
),
cop_i AS (
    SELECT {fe} AS fonte, e.numero_guia, e.competencia, COUNT(*) AS n,
           COUNT(*) FILTER (WHERE {_INF}) AS n_inf,
           COALESCE(SUM(e.valor_coparticipacao) FILTER (WHERE {_INF}), 0) AS s,
           MAX(e.competencia_apresentacao) AS apresentacao, {agg_i}
    FROM eventos_assistenciais e
    WHERE e.tenant_id = :{p} AND e.numero_guia IS NOT NULL
      AND EXISTS (SELECT 1 FROM cop_h h WHERE {fh} = {fe} AND h.numero_guia = e.numero_guia)
    GROUP BY 1, 2, 3
),
cop_g AS (
    SELECT h.fonte, h.numero_guia, h.v AS h, COALESCE(i.n, 0) AS n, COALESCE(i.n_inf, 0) AS n_inf,
           COALESCE(i.s, 0) AS s, i.id_beneficiario, i.id_contrato, i.id_plano, i.id_regiao,
           i.apresentacao,
           CASE WHEN COALESCE(i.n, 0) = 0 THEN '{SEM_ITENS}'
                WHEN i.n_inf = 0 THEN '{SO_GUIA}'
                WHEN i.n_inf = i.n AND abs(i.s - h.v) <= {TOL} THEN '{RECONCILIADA}'
                WHEN i.n_inf < i.n AND i.s BETWEEN LEAST(0, h.v) - {TOL} AND GREATEST(0, h.v) + {TOL}
                     THEN '{PARCIAL}'
                ELSE '{DIVERGENTE}' END AS situacao
    FROM (SELECT fonte, numero_guia, SUM(v) AS v FROM cop_h GROUP BY 1, 2) h
    LEFT JOIN (
        SELECT fonte, numero_guia, SUM(n) AS n, SUM(n_inf) AS n_inf, SUM(s) AS s,
               MAX(apresentacao) AS apresentacao, {", ".join(_unico(d) for d in dims)}
        FROM cop_i GROUP BY 1, 2
    ) i ON i.fonte = h.fonte AND i.numero_guia = h.numero_guia
),
cop_r AS (
    SELECT g.fonte, g.numero_guia, x.competencia, SUM(x.v) AS v
    FROM cop_g g
    JOIN (SELECT fonte, numero_guia, competencia, v, TRUE AS cab FROM cop_h
          UNION ALL
          SELECT fonte, numero_guia, competencia, -s, FALSE FROM cop_i) x
      ON x.fonte = {fg} AND x.numero_guia = g.numero_guia
    WHERE g.situacao <> '{RECONCILIADA}' AND (x.cab OR g.situacao = '{PARCIAL}')
    GROUP BY 1, 2, 3
    HAVING SUM(x.v) <> 0
),
ev AS (
    SELECT e.tenant_id, e.id, e.id_beneficiario, e.id_prestador, e.id_procedimento,
           e.id_especialidade, e.id_regiao, e.id_contrato, e.id_plano, e.id_estabelecimento,
           e.id_prestador_solicitante, e.data_evento, e.competencia, e.competencia_apresentacao,
           e.numero_guia, e.natureza_lancamento, e.tipo_atendimento, e.quantidade,
           e.valor_apresentado, e.valor_glosado, e.valor_pago,
           CASE WHEN g.situacao IN ({", ".join(f"'{s}'" for s in ITENS_DESCARTADOS)}) THEN 0
                ELSE e.valor_coparticipacao END AS valor_coparticipacao,
           e.source_connection_id, FALSE AS linha_guia
    FROM eventos_assistenciais e
    LEFT JOIN cop_g g ON g.fonte = {fe} AND g.numero_guia = e.numero_guia
    WHERE e.tenant_id = :{p}
    UNION ALL
    SELECT CAST(:{p} AS varchar), NULL::bigint, g.id_beneficiario, NULL::int, NULL::int, NULL::int,
           g.id_regiao, g.id_contrato, g.id_plano, NULL::int, NULL::int, NULL::date, r.competencia,
           g.apresentacao, g.numero_guia, NULL::varchar, NULL::varchar, 0, 0::numeric, 0::numeric,
           0::numeric, r.v, NULLIF(g.fonte, -1), TRUE
    FROM cop_r r JOIN cop_g g ON g.fonte = r.fonte AND g.numero_guia = r.numero_guia
)"""


def cte_resumo_por_competencia(p: str = "tenant") -> str:
    """CTE `cop_comp` (exige `cte_eventos` antes): por competência, coparticipação sem item
    e nº de guias divergentes (pela competência do cabeçalho)."""
    return f"""
cop_comp AS (
    SELECT competencia, SUM(sem_item) AS sem_item, SUM(divergentes) AS divergentes
    FROM (SELECT competencia, v AS sem_item, 0 AS divergentes FROM cop_r
          UNION ALL
          SELECT h.competencia, 0, COUNT(DISTINCT h.numero_guia)
          FROM cop_h h JOIN cop_g g ON g.fonte = h.fonte AND g.numero_guia = h.numero_guia
          WHERE g.situacao = '{DIVERGENTE}' GROUP BY h.competencia) z
    GROUP BY competencia
)"""
