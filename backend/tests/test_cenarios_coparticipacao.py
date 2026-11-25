"""Coparticipação V1 — laboratório item × guia com resultado conhecido.

Banco próprio (`w2health_test_coparticipacao`), tenants `w2h-coparticipacao` e
`w2h-coparticipacao-b` (`app/seed/cenarios_coparticipacao.py`). Valores esperados no
`GABARITO` do laboratório, calculados à mão.
"""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.analytics import coparticipacao as cop
from app.analytics import investigacao, sinistralidade
from app.analytics import reconciliacao_financeira as rf
from app.analytics.completude import _triangulo
from app.data_platform import readiness
from app.data_platform.silver import derive_canonical
from app.db.tenant_scope import bind_tenant
from app.repositories import analytics_repo as repo
from app.seed import cenarios_coparticipacao as lab
from tests.conftest import recreate_database

pytestmark = pytest.mark.scenarios

MAR, ABR = lab.MAR, lab.ABR
G = lab.GABARITO


@pytest.fixture(scope="session")
def cop_maker():
    import app.models  # noqa: F401
    from app.db.base import create_all

    engine, _ = recreate_database("w2health_test_coparticipacao")
    create_all(engine)
    Maker = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Maker() as s:
        lab.run_lab(s, verbose=False)
    yield Maker
    engine.dispose()


def _sessao(maker, tenant):
    s = maker()
    bind_tenant(s, tenant)
    return s


@pytest.fixture
def cp(cop_maker):
    s = _sessao(cop_maker, lab.TENANT)
    try:
        yield s
    finally:
        s.rollback()
        s.close()


def _gold(s, comp: date) -> dict:
    return dict(s.execute(text(
        "SELECT * FROM agg_sinistralidade_competencia WHERE tenant_id = :t AND competencia = :c"),
        {"t": lab.TENANT, "c": comp}).mappings().one())


def _copart_guia(s, comp: date) -> dict[str, float]:
    """Coparticipação consolidada por guia na competência, lida da base única `ev`."""
    rows = s.execute(text(
        f"WITH {cop.cte_eventos('t')} SELECT numero_guia, SUM(valor_coparticipacao) AS v "
        "FROM ev WHERE competencia = :c GROUP BY numero_guia"), {"t": lab.TENANT, "c": comp}).all()
    return {g: float(v) for g, v in rows}


# --------------------------------------------------------------------------- regra pura
@pytest.mark.parametrize("n,inf,s,h,esperado", [
    (3, 3, 35, None, cop.SEM_GUIA),
    (3, 3, 35, 35, cop.RECONCILIADA),
    (3, 3, 35.004, 35, cop.RECONCILIADA),
    (2, 2, 25, 40, cop.DIVERGENTE),
    (2, 1, 20, 35, cop.PARCIAL),
    (2, 1, 50, 35, cop.DIVERGENTE),        # parcial com itens acima da guia
    (2, 0, 0, 35, cop.SO_GUIA),
    (0, 0, 0, 35, cop.SEM_ITENS),
    (1, 1, 0, 0, cop.RECONCILIADA),        # coparticipação zero informada nos dois níveis
    (2, 1, -10, -30, cop.PARCIAL),         # guia de estorno
])
def test_classificacao_guia_item(n, inf, s, h, esperado):
    assert cop.classificar(n, inf, s, h) == esperado


def test_efeito_nunca_soma_guia_e_itens():
    for n, inf, s, h in ((3, 3, 35, 35), (2, 2, 25, 40), (2, 1, 20, 35), (2, 0, 0, 35)):
        e = cop.efeito(n, inf, s, h)
        assert e.consolidado == pytest.approx(h)          # nunca s + h
        assert e.detalhado + e.sem_item == pytest.approx(e.consolidado)


# --------------------------------------------------------------------------- cenários
def test_situacao_de_cada_guia(cp):
    rows = cp.execute(text(
        f"WITH {cop.cte_eventos('t')} SELECT numero_guia, situacao FROM cop_g"),
        {"t": lab.TENANT}).all()
    assert {g: s for g, s in rows if g in G["situacao"]} == G["situacao"], rows


def test_total_financeiro_nunca_duplicado(cp):
    g = _gold(cp, MAR)
    assert float(g["coparticipacao"]) == pytest.approx(G["copart_mar"])
    assert float(g["coparticipacao"]) != pytest.approx(G["copart_mar_se_somasse_tudo"])
    assert float(g["despesa_bruta"]) == pytest.approx(G["bruta_mar"])
    assert float(g["despesa_liquida"]) == pytest.approx(G["bruta_mar"] - G["copart_mar"])
    assert _copart_guia(cp, MAR) == pytest.approx(G["copart_guia_mar"])


def test_itens_reconciliados_somam_o_total_da_guia(cp):
    """G03: guia 35 e itens 20+5+10 — vale o item (detalhe) e o total continua 35."""
    itens = cp.execute(text(
        f"WITH {cop.cte_eventos('t')} SELECT SUM(valor_coparticipacao) FROM ev "
        "WHERE numero_guia = 'G03' AND NOT linha_guia"), {"t": lab.TENANT}).scalar_one()
    linha_guia = cp.execute(text(
        f"WITH {cop.cte_eventos('t')} SELECT COUNT(*) FROM ev WHERE numero_guia = 'G03' AND linha_guia"),
        {"t": lab.TENANT}).scalar_one()
    assert float(itens) == pytest.approx(35) and linha_guia == 0


def test_valor_da_guia_nao_vira_procedimento(cp):
    """Por procedimento só entra o que a origem apurou NO ITEM; G02 (só guia), G04
    (divergente) e o resto da G05 (parcial) ficam fora — e somam exatamente o "sem item"."""
    proc = {k: float(v["coparticipacao"]) for k, v in repo.dimensao_mes(cp, MAR, "procedimento").items()}
    ids = dict(cp.execute(text("SELECT codigo, id::text FROM procedimentos WHERE tenant_id = :t"),
                          {"t": lab.TENANT}).all())
    assert {c: proc[ids[c]] for c in ids} == pytest.approx(G["copart_procedimento_mar"])
    g = _gold(cp, MAR)
    assert float(g["coparticipacao_sem_item"]) == pytest.approx(G["copart_sem_item_mar"])
    assert sum(proc.values()) + float(g["coparticipacao_sem_item"]) == pytest.approx(G["copart_mar"])
    for dim in ("tipo_atendimento", "prestador", "especialidade", "grupo_despesa"):
        d = repo.dimensao_mes(cp, MAR, dim)
        assert None not in d and "None" not in d, dim
        assert sum(float(v["coparticipacao"]) for v in d.values()) == pytest.approx(
            G["copart_mar"] - G["copart_sem_item_mar"]), dim


def test_indicadores_consolidados_contem_a_guia(cp):
    """Contrato, plano, faixa etária e beneficiário recebem a coparticipação da guia."""
    for dim in ("contrato", "plano", "faixa_etaria", "sexo", "regiao"):
        d = repo.dimensao_mes(cp, MAR, dim)
        assert sum(float(v["coparticipacao"]) for v in d.values()) == pytest.approx(G["copart_mar"]), dim
        assert sum(int(v["eventos"]) for v in d.values()) == int(_gold(cp, MAR)["eventos"]), dim
    ctr = cp.execute(text("SELECT coparticipacao, despesa_liquida, eventos FROM agg_contrato_competencia "
                          "WHERE tenant_id = :t AND competencia = :c"), {"t": lab.TENANT, "c": MAR}).one()
    assert float(ctr[0]) == pytest.approx(G["copart_mar"])
    assert float(ctr[1]) == pytest.approx(G["bruta_mar"] - G["copart_mar"])
    ben = dict(cp.execute(text(
        "SELECT b.codigo, a.coparticipacao FROM agg_beneficiario_competencia a "
        "JOIN beneficiarios b ON b.id = a.id_beneficiario WHERE a.tenant_id = :t AND a.competencia = :c"),
        {"t": lab.TENANT, "c": MAR}).all())
    assert {k[2:]: float(v) for k, v in ben.items()} == pytest.approx(G["copart_guia_mar"])


def test_guia_divergente_classificada(cp):
    g = _gold(cp, MAR)
    assert g["guias_coparticipacao_divergentes"] == G["divergentes_mar"]
    checks = {(v.check_id, v.escopo): v for v in rf.verificar(cp)}
    w = checks[("coparticipacao_guia_vs_itens", "2026-03")]
    assert w.status == rf.WARNING and w.esperado == pytest.approx(40) and w.obtido == pytest.approx(25)


def test_estorno_e_ajuste_por_lancamento(cp):
    """G08: 30 em mar; estorno −30 e ajuste +12 em abr (lançamentos próprios). Abril não tem
    item: a coparticipação negativa AUMENTA a despesa líquida em R$ 18."""
    assert _copart_guia(cp, MAR)["G08"] == pytest.approx(30)
    g = _gold(cp, ABR)
    assert float(g["coparticipacao"]) == pytest.approx(G["copart_abr"])
    assert float(g["despesa_liquida"]) == pytest.approx(-G["copart_abr"])
    assert g["eventos"] == 0 and float(g["despesa_bruta"]) == 0


def test_zero_e_ausencia_nao_sao_erro(cp):
    assert _copart_guia(cp, MAR)["G06"] == 0 and _copart_guia(cp, MAR)["G07"] == 0
    g07 = cp.execute(text("SELECT granularidade_coparticipacao FROM eventos_assistenciais "
                          "WHERE tenant_id = :t AND numero_guia = 'G07'"), {"t": lab.TENANT}).scalar_one()
    g06 = cp.execute(text("SELECT granularidade_coparticipacao FROM eventos_assistenciais "
                          "WHERE tenant_id = :t AND numero_guia = 'G06'"), {"t": lab.TENANT}).scalar_one()
    assert g07 is None and g06 == "item"  # não informado ≠ zero informado


def test_sem_desconto_duplo_nas_duas_semanticas_do_valor_pago(cp):
    rows = {g: r for g, *r in cp.execute(text(
        "SELECT numero_guia, valor_pago, valor_pago_origem, "
        "valor_apresentado - valor_glosado - valor_coparticipacao FROM eventos_assistenciais "
        "WHERE tenant_id = :t AND numero_guia IN ('G12', 'G13')"), {"t": lab.TENANT}).all()}
    assert rows["G12"] == [pytest.approx(100), "ajustado", pytest.approx(80)]
    assert rows["G13"] == [pytest.approx(100), "informado", pytest.approx(80)]


def test_derivacao_canonica_semantica():
    base = {"data_evento": MAR, "valor_apresentado": 100, "valor_glosado": 10}
    antes = derive_canonical("evento_assistencial", {**base, "valor_pago": 90, "valor_coparticipacao": 20})
    liq = derive_canonical("evento_assistencial", {**base, "valor_pago": 70, "valor_coparticipacao": 20},
                           "liquido_coparticipacao")
    guia = derive_canonical("evento_assistencial", {**base, "valor_pago": 70,
                                                    "granularidade_coparticipacao": "guia"},
                            "liquido_coparticipacao")
    nada = derive_canonical("evento_assistencial", dict(base))
    assert (antes["valor_pago"], antes["granularidade_coparticipacao"]) == (90, "item")
    assert (liq["valor_pago"], liq["valor_pago_origem"]) == (90, "ajustado")
    # copart só na guia: parcela do item desconhecida → aprovado = apresentado − glosado
    assert (guia["valor_pago"], guia["valor_pago_origem"], guia["valor_coparticipacao"]) == (90, "derivado", 0)
    assert nada["granularidade_coparticipacao"] is None and nada["valor_coparticipacao"] == 0


def test_reconciliacao_financeira_sem_fail(cp):
    vs = rf.verificar(cp)
    falhas = [v.as_dict() for v in vs if v.status == rf.FAIL]
    assert not falhas, falhas
    sem_dup = {v.escopo: v for v in vs if v.check_id == "coparticipacao_sem_dupla_contagem"}
    assert sem_dup["2026-03"].status == rf.PASS and sem_dup["2026-03"].obtido == pytest.approx(G["copart_mar"])
    assert sem_dup["2026-04"].status == rf.PASS and sem_dup["2026-04"].obtido == pytest.approx(G["copart_abr"])


def test_investigacao_reconcilia_com_a_coparticipacao_da_guia(cp):
    r = investigacao.investigar(cp, ABR)
    dec, v = r["decomposicao"], r["variacao"]
    assert dec["reconciliacao"]["ok"]
    assert v["coparticipacao_anterior"] == pytest.approx(G["copart_mar"])
    assert v["coparticipacao_atual"] == pytest.approx(G["copart_abr"])
    assert v["despesa_liquida_anterior"] == pytest.approx(G["bruta_mar"] - G["copart_mar"])
    ef = {e["codigo"]: e["valor"] for e in dec["efeitos"]}
    assert ef["coparticipacao"] == pytest.approx(-(G["copart_abr"] - G["copart_mar"]))
    # escopo de procedimento: só o detalhe do item
    ids = dict(cp.execute(text("SELECT codigo, id::text FROM procedimentos WHERE tenant_id = :t"),
                          {"t": lab.TENANT}).all())
    p = investigacao.investigar(cp, ABR, dimensao="procedimento", chave=ids["CONS"])
    assert p["variacao"]["coparticipacao_anterior"] == pytest.approx(G["copart_procedimento_mar"]["CONS"])


def test_composicao_mostra_a_cobertura(cp):
    c = sinistralidade.composicao(cp, MAR)
    assert c["atual"]["coparticipacao_sem_item"] == pytest.approx(G["copart_sem_item_mar"])
    assert c["atual"]["guias_coparticipacao_divergentes"] == 1
    ids = dict(cp.execute(text("SELECT codigo, id::text FROM procedimentos WHERE tenant_id = :t"),
                          {"t": lab.TENANT}).all())
    p = sinistralidade.composicao(cp, MAR, dimensao="procedimento", chave=ids["CONS"])
    assert "aviso_coparticipacao" in p and "120,00" in p["aviso_coparticipacao"]


def test_completude_usa_a_mesma_base(cp):
    rows, _ = _triangulo(cp)
    assert sum(float(r["liquida"]) for r in rows if r["competencia"] == MAR) == pytest.approx(
        G["bruta_mar"] - G["copart_mar"])


def test_prontidao_reconhece_coparticipacao(cop_maker):
    """A guia sozinha também conta como coparticipação disponível (tenant B só tem guia)."""
    for tenant in (lab.TENANT, lab.TENANT_B):
        s = _sessao(cop_maker, tenant)
        try:
            assert readiness.signals(s, tenant)["coparticipacao"], tenant
        finally:
            s.close()


def test_mesmo_codigo_de_guia_em_outro_tenant(cop_maker):
    """Cenário 10: `G01` existe nos dois tenants; cada um vê só o seu."""
    b = _sessao(cop_maker, lab.TENANT_B)
    try:
        g = dict(b.execute(text(
            "SELECT * FROM agg_sinistralidade_competencia WHERE tenant_id = :t AND competencia = :c"),
            {"t": lab.TENANT_B, "c": MAR}).mappings().one())
        assert float(g["coparticipacao"]) == pytest.approx(G["copart_tenant_b"])
        n = b.execute(text(f"WITH {cop.cte_eventos('t')} SELECT COUNT(*) FROM cop_g"),
                      {"t": lab.TENANT_B}).scalar_one()
        assert n == 1
    finally:
        b.close()
    a = _sessao(cop_maker, lab.TENANT)
    try:
        assert _copart_guia(a, MAR)["G01"] == pytest.approx(G["copart_guia_mar"]["G01"])
    finally:
        a.close()
