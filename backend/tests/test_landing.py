"""Landing dos extratores: detecção de pacotes e conversão da operadora em tenant."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.data_platform import landing
from app.models import SourceConnection, Tenant
from app.saas import audit

ANS = "912345"


def _pacote(raiz, tenant="ans-912345", execucao="20261218T010000Z", manifest=True, ans=ANS):
    pasta = raiz / tenant / "mv_dbaps" / execucao
    (pasta / "cadastros").mkdir(parents=True)
    (pasta / "operadora.json").write_text(json.dumps(
        {"nome": "OPERADORA TESTE", "razao_social": "OPERADORA TESTE LTDA", "cnpj": "00000000000191",
         "registro_ans": ans, "uf": "SP"}), encoding="utf-8")
    if manifest:
        (pasta / "manifest.json").write_text(json.dumps(
            {"versao": "mv_dbaps-1.2", "tenant": tenant, "execucao": execucao,
             "competencias": [{"competencia": "2026-10", "bignumbers": {
                 "faturamento_emitido": "100.50", "contas_apresentado": "80", "glosa": "5"}}]}),
            encoding="utf-8")
    return pasta


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    monkeypatch.setattr(landing, "raiz", lambda: tmp_path)
    return tmp_path


def test_so_pacote_completo_aparece(raiz):
    _pacote(raiz)
    _pacote(raiz, execucao="20261218T020000Z", manifest=False)  # extração em andamento
    (raiz / "ans-912345" / "outra_fonte" / "20261218T030000Z").mkdir(parents=True)
    ps = landing.pacotes()
    assert [p.id for p in ps] == ["ans-912345:mv_dbaps:20261218T010000Z"]
    assert ps[0].competencias() == ["2026-10"]


@pytest.mark.parametrize("pid", ["../etc:mv_dbaps:20261218T010000Z", "ans-912345:mv_dbaps:..",
                                 "ans-912345:mv_dbaps:20261218T020000Z", ""])
def test_id_invalido_ou_incompleto_e_recusado(raiz, pid):
    _pacote(raiz)
    _pacote(raiz, execucao="20261218T020000Z", manifest=False)
    with pytest.raises(landing.LandingError):
        landing.pacote(pid)


def test_converte_operadora_em_tenant_unico_por_registro_ans(raiz, iso_env):
    p = landing.pacote(_pacote(raiz).parent.parent.name + ":mv_dbaps:20261218T010000Z")
    actor = audit.Actor(email="teste@w2.example", role="SUPER_ADMIN")
    with iso_env.owner() as db:
        assert landing.resumo(db, p)["status"] == "NOVA"
        t, fonte = landing.criar_tenant(db, p, code=None, name=None, plan_code="ENTERPRISE",
                                        actor=actor, email="teste@w2.example")
        assert (t.id, t.registro_ans, t.cnpj) == ("ans-912345", ANS, "00000000000191")
        r = landing.resumo(db, p)
        assert r["tenant"]["id"] == "ans-912345" and r["status"] == "TENANT_SEM_CARGA"
        assert r["totais"]["faturamento_emitido"] == 100.5
        c = db.execute(select(SourceConnection).where(SourceConnection.id == fonte)).scalar_one()
        assert c.configuration["mapping_id"] == "mv_dbaps"

        # a mesma operadora (registro ANS) nunca vira um segundo tenant
        outro = landing.pacote(_pacote(raiz, tenant="outro-codigo").parent.parent.name
                               + ":mv_dbaps:20261218T010000Z")
        with pytest.raises(landing.LandingError, match="já é o tenant"):
            landing.criar_tenant(db, outro, code="outro-codigo", name=None, plan_code="ENTERPRISE",
                                 actor=actor, email="teste@w2.example")
        assert db.execute(select(Tenant).where(Tenant.id == "outro-codigo")).scalar_one_or_none() is None
