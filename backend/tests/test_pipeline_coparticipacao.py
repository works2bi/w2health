"""Coparticipação V1 — item × guia pelo pipeline REAL (mapping `generic_operator` v2).

    CSV → RAW → mapping → DQ → Silver → Gold → reconciliação financeira → API

* guia reconciliada, só na guia e divergente na mesma carga — total sem dupla contagem;
* reprocessar o MESMO pacote não duplica; um ajuste com id próprio entra uma vez;
* guia sem item carregado e `valor_pago` líquido declarado como "antes" BLOQUEIAM a carga;
* o mesmo código de guia em dois tenants não se mistura.
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.analytics import reconciliacao_financeira as rf
from app.db.tenant_scope import bind_tenant
from tests.conftest import SUPERADMIN_EMAIL, create_tenant, create_user, iso_client, upload_and_wait
from tests.test_pipeline_e2e import _pacote

pytestmark = pytest.mark.scenarios

CSV_P, CSV_Q = "csv-cop", "csv-cop2"
MES = "2026-03"
_CAB_GUIA = ["id_lancamento", "nr_guia", "competencia", "vl_coparticipacao", "natureza"]


def _csv(cab: list[str], linhas: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(cab)
    w.writerows(linhas)
    return buf.getvalue().encode()


def _ler(data: bytes) -> tuple[list[str], list[dict]]:
    r = csv.DictReader(io.StringIO(data.decode()), delimiter=";")
    return list(r.fieldnames), list(r)


def _d(v: str) -> Decimal:
    return Decimal((v or "0").replace(",", "."))


def _br(v: Decimal) -> str:
    return f"{v:.2f}".replace(".", ",")


def _mes(r: dict) -> str:
    return f"{r['dt_atendimento'][6:]}-{r['dt_atendimento'][3:5]}"


def _pacote_v2(pacote: dict[str, bytes]) -> tuple[dict[str, bytes], dict]:
    """Pacote v1 → v2: guia = beneficiário × mês. Em mar/2026 escolhe três guias com 2+
    itens com coparticipação: REC (guia = itens), SO (só guia: itens vazios) e DIV
    (guia = itens + 7). Devolve também o gabarito calculado direto do arquivo."""
    cab, linhas = _ler(pacote["eventos.csv"])
    por_guia: dict[str, list[dict]] = {}
    for r in linhas:
        r["nr_guia"] = f"G-{r['matricula']}-{_mes(r).replace('-', '')}"
        r["granularidade_copart"] = ""
        por_guia.setdefault(r["nr_guia"], []).append(r)
    candidatas = sorted(g for g, its in por_guia.items()
                        if g.endswith(MES.replace("-", "")) and len(its) >= 2
                        and all(_d(i["vl_coparticipacao"]) > 0 for i in its))
    rec, so, div = candidatas[:3]
    soma = {g: sum(_d(i["vl_coparticipacao"]) for i in por_guia[g]) for g in (rec, so, div)}
    for i in por_guia[so]:
        i["vl_coparticipacao"], i["granularidade_copart"] = "", "guia"
    cabecalhos = [[f"{rec}-C", rec, MES, _br(soma[rec]), "normal"],
                  [f"{so}-C", so, MES, _br(soma[so]), ""],
                  [f"{div}-C", div, MES, _br(soma[div] + 7), "normal"]]
    copart_itens_mes = sum(_d(r["vl_coparticipacao"]) for r in linhas if _mes(r) == MES)
    files = dict(pacote)
    files["eventos.csv"] = _csv(cab + ["nr_guia", "granularidade_copart"],
                                [[r[c] for c in cab + ["nr_guia", "granularidade_copart"]] for r in linhas])
    files["coparticipacoes_guia.csv"] = _csv(_CAB_GUIA, cabecalhos)
    gab = {"rec": rec, "so": so, "div": div, "soma": soma, "cabecalhos": cabecalhos,
           # itens do mês (SO já zerado) + guia SO + diferença da DIV (vale a guia)
           "copart_mes": copart_itens_mes + soma[so] + 7,
           "sem_item": soma[so] + soma[div] + 7}
    return files, gab


def _fonte(sa, tenant: str) -> int:
    r = sa.post(f"/api/admin/tenants/{tenant}/sources", json={
        "name": "Pacote CSV v2", "source_type": "FILE", "source_system": "generic_csv",
        "configuration": {"mapping_id": "generic_operator", "mapping_version": 2}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture(scope="module")
def env_p(iso_env, tmp_path_factory):
    for t in (CSV_P, CSV_Q):
        create_tenant(iso_env, t)
    create_user(iso_env, "csv.cop@iso.example", tenant=CSV_P, role="MANAGER")
    sa = iso_client(iso_env, SUPERADMIN_EMAIL, None)
    fonte = _fonte(sa, CSV_P)
    files, gab = _pacote_v2(_pacote(tmp_path_factory.mktemp("pcop"), seed=55, benef=120))
    run = upload_and_wait(sa, CSV_P, fonte, files)
    return {"sa": sa, "fonte": fonte, "files": files, "gab": gab, "run": run, "iso": iso_env}


def _gold(iso, tenant: str) -> dict:
    with iso.owner() as s:
        return dict(s.execute(text(
            "SELECT coparticipacao, coparticipacao_sem_item, guias_coparticipacao_divergentes "
            "FROM agg_sinistralidade_competencia WHERE tenant_id = :t AND competencia = :c"),
            {"t": tenant, "c": f"{MES}-01"}).mappings().one())


def _detalhe(env, run) -> dict:
    return env["sa"].get(f"/api/admin/tenants/{CSV_P}/ingestion-runs/{run['ingestion_run_id']}").json()


def test_carga_publicada_sem_dupla_contagem(env_p):
    r = env_p["run"]
    assert r["status"] == "SUCCESS" and r["stage"] == "AVAILABLE", r
    g, gab = _gold(env_p["iso"], CSV_P), env_p["gab"]
    assert Decimal(str(g["coparticipacao"])) == gab["copart_mes"]
    assert Decimal(str(g["coparticipacao_sem_item"])) == gab["sem_item"]
    assert g["guias_coparticipacao_divergentes"] == 1
    det = _detalhe(env_p, r)
    dq = {(d["rule_id"], d["severity"]) for d in det["data_quality"]}
    assert ("coparticipacao_guia_divergente", "WARNING") in dq
    rec = {(c["check_id"], c["scope"]): c["status"] for c in det["reconciliation"]}
    assert rec[("coparticipacao_sem_dupla_contagem", MES)] == "PASS"
    assert "FAIL" not in rec.values()


def test_granularidade_preservada_na_silver(env_p):
    gab = env_p["gab"]
    with env_p["iso"].owner() as s:
        so = s.execute(text(
            "SELECT DISTINCT granularidade_coparticipacao, valor_coparticipacao FROM eventos_assistenciais "
            "WHERE tenant_id = :t AND numero_guia = :g"), {"t": CSV_P, "g": gab["so"]}).all()
        rec = s.execute(text(
            "SELECT DISTINCT granularidade_coparticipacao FROM eventos_assistenciais "
            "WHERE tenant_id = :t AND numero_guia = :g"), {"t": CSV_P, "g": gab["rec"]}).scalars().all()
    assert so == [("guia", 0)] and rec == ["item"]


def test_api_composicao_expoe_a_cobertura(env_p):
    c = iso_client(env_p["iso"], "csv.cop@iso.example", CSV_P)
    r = c.get("/api/analytics/sinistralidade/composicao", params={"competencia": MES})
    assert r.status_code == 200, r.text
    a = r.json()["atual"]
    assert Decimal(str(a["coparticipacao_sem_item"])) == env_p["gab"]["sem_item"]
    assert a["guias_coparticipacao_divergentes"] == 1


def test_reprocessar_o_mesmo_pacote_nao_duplica(env_p):
    antes = _gold(env_p["iso"], CSV_P)
    # mesmo conteúdo + um ajuste de guia com id PRÓPRIO (não é reenvio idêntico)
    files = dict(env_p["files"])
    rec = env_p["gab"]["rec"]
    files["coparticipacoes_guia.csv"] = _csv(_CAB_GUIA, env_p["gab"]["cabecalhos"]
                                             + [[f"{rec}-AJ", rec, MES, "3,00", "ajuste"]])
    r = upload_and_wait(env_p["sa"], CSV_P, env_p["fonte"], files)
    assert r["status"] == "SUCCESS", r
    depois = _gold(env_p["iso"], CSV_P)
    # a guia REC deixou de bater (itens ≠ guia + ajuste) → vale a guia: +3, e vira divergente
    assert Decimal(str(depois["coparticipacao"])) == Decimal(str(antes["coparticipacao"])) + 3
    assert depois["guias_coparticipacao_divergentes"] == 2
    with env_p["iso"].owner() as s:
        n = s.execute(text("SELECT count(*) FROM coparticipacoes_guia WHERE tenant_id = :t"),
                      {"t": CSV_P}).scalar_one()
    assert n == 4
    # reprocessa a competência SEM o ajuste (pacote novo — reenvio byte a byte idêntico é
    # reconhecido como duplicado e nem é processado): o ajuste sai, nada acumula
    sem_ajuste = [list(c) for c in env_p["gab"]["cabecalhos"]]
    sem_ajuste[1][4] = "normal"  # vazio = normal: mesmo significado, outro arquivo
    files["coparticipacoes_guia.csv"] = _csv(_CAB_GUIA, sem_ajuste)
    r = upload_and_wait(env_p["sa"], CSV_P, env_p["fonte"], files)
    assert r["status"] == "SUCCESS", r
    assert _gold(env_p["iso"], CSV_P) == antes
    with env_p["iso"].owner() as s:
        n = s.execute(text("SELECT count(*) FROM coparticipacoes_guia WHERE tenant_id = :t"),
                      {"t": CSV_P}).scalar_one()
    assert n == 3


def test_guia_sem_itens_bloqueia(env_p):
    antes = _gold(env_p["iso"], CSV_P)
    files = dict(env_p["files"])
    files["coparticipacoes_guia.csv"] = _csv(_CAB_GUIA, env_p["gab"]["cabecalhos"]
                                             + [["X-1", "G-NAO-EXISTE", MES, "10,00", ""]])
    r = upload_and_wait(env_p["sa"], CSV_P, env_p["fonte"], files)
    assert r["status"] == "FAILED" and r["stage"] == "RECEIVED", r
    dq = {(d["rule_id"], d["severity"]) for d in _detalhe(env_p, r)["data_quality"]}
    assert ("coparticipacao_guia_inexistente", "ERROR") in dq
    assert _gold(env_p["iso"], CSV_P) == antes


def test_valor_pago_liquido_declarado_como_antes_bloqueia(env_p):
    """A origem manda vl_pago JÁ líquido de coparticipação, mas o mapping declara
    `antes_coparticipacao`: publicar deixaria a semântica errada — a carga é bloqueada."""
    antes = _gold(env_p["iso"], CSV_P)
    cab, linhas = _ler(env_p["files"]["eventos.csv"])
    for r in linhas:
        if _d(r["vl_coparticipacao"]) > 0:
            r["vl_pago"] = _br(_d(r["vl_pago"]) - _d(r["vl_coparticipacao"]))
    files = dict(env_p["files"])
    files["eventos.csv"] = _csv(cab, [[r[c] for c in cab] for r in linhas])
    r = upload_and_wait(env_p["sa"], CSV_P, env_p["fonte"], files)
    assert r["status"] == "FAILED" and r["stage"] == "RECEIVED", r
    dq = {(d["rule_id"], d["severity"]) for d in _detalhe(env_p, r)["data_quality"]}
    assert ("semantica_valor_pago_divergente", "ERROR") in dq
    assert _gold(env_p["iso"], CSV_P) == antes


def test_mesmo_codigo_de_guia_em_outro_tenant(env_p):
    """O outro tenant carrega o MESMO pacote com a guia SO valendo 999,00 — o primeiro não
    muda e cada um enxerga só o seu (RLS + chave tenant × fonte × guia)."""
    antes = _gold(env_p["iso"], CSV_P)
    sa = env_p["sa"]
    fonte_q = _fonte(sa, CSV_Q)
    gab = env_p["gab"]
    files = dict(env_p["files"])
    files["coparticipacoes_guia.csv"] = _csv(_CAB_GUIA, [[f"{gab['so']}-C", gab["so"], MES, "999,00", ""]])
    r = upload_and_wait(sa, CSV_Q, fonte_q, files)
    assert r["status"] == "SUCCESS", r
    assert _gold(env_p["iso"], CSV_P) == antes
    q = _gold(env_p["iso"], CSV_Q)
    assert Decimal(str(q["coparticipacao_sem_item"])) == Decimal("999.00")
    with env_p["iso"].owner() as s:
        bind_tenant(s, CSV_P)
        falhas = [v.as_dict() for v in rf.verificar(s) if v.status == rf.FAIL]
    assert not falhas, falhas
