"""Big numbers por competência: os números que a operadora confere contra os relatórios dela.

Faturamento emitido, contraprestação, contas médicas (apresentado, glosa, pago), copart,
despesa líquida e sinistralidade, uma linha por competência. Se esses números não baterem
com o relatório do cliente na mesma competência, nenhuma análise vale (é a primeira tela
do onboarding de dados).

* Contas, receita e sinistralidade vêm da Gold (`agg_sinistralidade_competencia`): são os
  MESMOS números das demais telas, nunca um cálculo paralelo.
* Faturamento emitido vem da Silver (`faturas`): Σ valor total dos títulos com status
  `emitida`. Títulos cancelados aparecem à parte e não somam.
* Contas médicas em DUAS bases de mês, sempre lado a lado: pela competência da FATURA do
  prestador (a da Gold, base da sinistralidade) e pelo mês de APRESENTAÇÃO da conta
  (`competencia_apresentacao`). Relatórios do ERP usam uma ou outra; mostrar as duas evita
  "não bateu" por diferença de critério.
* Faturamento ≠ receita: o título inclui copart, taxas e outros lançamentos; a receita é
  só a contraprestação reconhecida (base da sinistralidade).
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.tenant_scope import tenant_of as _t
from app.repositories import analytics_repo as repo


def _f(x) -> float:
    return round(float(x), 2) if x is not None else 0.0


def _faturamento(session: Session) -> dict[date, dict]:
    rows = session.execute(
        text(
            """
            SELECT competencia_faturamento AS competencia,
                   SUM(COALESCE(valor_total, valor_bruto))
                       FILTER (WHERE COALESCE(status, 'emitida') = 'emitida') AS emitido,
                   COUNT(*) FILTER (WHERE COALESCE(status, 'emitida') = 'emitida') AS titulos,
                   SUM(COALESCE(valor_total, valor_bruto))
                       FILTER (WHERE status = 'cancelada') AS cancelado,
                   COUNT(*) FILTER (WHERE status = 'cancelada') AS titulos_cancelados
            FROM faturas WHERE tenant_id = :t
            GROUP BY competencia_faturamento
            """
        ),
        {"t": _t(session)},
    ).mappings()
    return {r["competencia"]: dict(r) for r in rows}


def _apresentacao(session: Session) -> dict[date, dict]:
    """Contas pelo mês de apresentação: mesmos eventos da Gold, outro agrupamento."""
    rows = session.execute(
        text(
            """
            SELECT competencia_apresentacao AS competencia,
                   SUM(valor_apresentado) AS apresentado, SUM(valor_glosado) AS glosa,
                   COUNT(*) AS eventos
            FROM eventos_assistenciais
            WHERE tenant_id = :t AND competencia_apresentacao IS NOT NULL
            GROUP BY competencia_apresentacao
            """
        ),
        {"t": _t(session)},
    ).mappings()
    return {r["competencia"]: dict(r) for r in rows}


def tabela(session: Session, de: date | None = None, ate: date | None = None) -> list[dict]:
    """Uma linha por competência com dado (Gold ou faturas), em ordem cronológica."""
    gold = {r["competencia"]: r for r in repo.serie_sinistralidade(session)}
    fat = _faturamento(session)
    apr = _apresentacao(session)
    out = []
    for comp in sorted(set(gold) | set(fat) | set(apr)):
        if (de and comp < de) or (ate and comp > ate):
            continue
        g, ft, ap = gold.get(comp) or {}, fat.get(comp) or {}, apr.get(comp) or {}
        apresentado, glosa = _f(g.get("despesa_bruta")), _f(g.get("glosas"))
        divergente = g.get("receita_status") == "divergente"
        out.append({
            "competencia": comp.isoformat(),
            "faturamento_emitido": _f(ft.get("emitido")),
            "titulos_emitidos": int(ft.get("titulos") or 0),
            "faturamento_cancelado": _f(ft.get("cancelado")),
            "titulos_cancelados": int(ft.get("titulos_cancelados") or 0),
            "receita_contraprestacao": _f(g.get("receita")),
            "contas_apresentado": apresentado,
            "glosa": glosa,
            "contas_pago": round(apresentado - glosa, 2),
            # mesmas contas pelo mês de APRESENTAÇÃO (None = fonte sem essa data)
            "apres_apresentado": _f(ap["apresentado"]) if ap else None,
            "apres_glosa": _f(ap["glosa"]) if ap else None,
            "apres_pago": round(_f(ap["apresentado"]) - _f(ap["glosa"]), 2) if ap else None,
            "apres_eventos": int(ap["eventos"]) if ap else None,
            "coparticipacao": _f(g.get("coparticipacao")),
            "despesa_liquida": _f(g.get("despesa_liquida")),
            # receita divergente entre fontes: o indicador não é publicado (regra do produto)
            "sinistralidade": None if divergente or not g else _f(g.get("sinistralidade_liquida")),
            "receita_status": g.get("receita_status"),
            "beneficiarios_ativos": g.get("beneficiarios_ativos"),
            "eventos": g.get("eventos"),
        })
    return out
