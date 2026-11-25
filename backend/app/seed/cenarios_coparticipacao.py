"""Laboratório de coparticipação por ITEM e por GUIA (Coparticipação V1).

Tenant `w2h-coparticipacao`: uma guia por cenário, competência mar/2026 (o ajuste e o
estorno da G08 caem em abr/2026), um contrato e um plano. Resultado calculado à mão em
`GABARITO` e verificado por `tests/test_cenarios_coparticipacao.py`. Tenant
`w2h-coparticipacao-b` reutiliza o código de guia `G01` (o código de guia não é global).

    python -m app.seed.cenarios_coparticipacao

Os itens de G12/G13 passam pela MESMA derivação do pipeline (`silver.derive_canonical`)
com as duas semânticas de `valor_pago` — a despesa líquida tem de sair igual. Reprocessar
uma guia e a Data Quality (guia inexistente, semântica divergente) são exercitados pelo
pipeline real em `tests/test_pipeline_coparticipacao.py`.
"""

from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.data_platform.silver import MESES_PT, derive_canonical
from app.db.tenant_scope import bind_tenant
from app.models import (
    Beneficiario,
    Contrato,
    CoparticipacaoGuia,
    Especialidade,
    EventoAssistencial,
    Plano,
    PlanoContrato,
    Prestador,
    Procedimento,
    Receita,
    Regiao,
    Tenant,
)
from app.seed.aggregate import rebuild_aggregations
from app.seed.generator import wipe_dados

TENANT = "w2h-coparticipacao"
TENANT_B = "w2h-coparticipacao-b"
MAR, ABR = date(2026, 3, 1), date(2026, 4, 1)
RECEITA = Decimal("10000.00")
VALOR = {"CONS": Decimal("100.00"), "EXA": Decimal("50.00"), "EXB": Decimal("80.00")}
TIPO = {"CONS": "consulta", "EXA": "exame", "EXB": "exame"}

# guia -> (cenário, itens [(procedimento, coparticipação | None, granularidade)],
#          cabeçalhos [(id do lançamento, competência, valor, natureza)])
#  coparticipação None = não informada no item
GUIAS: dict[str, tuple[str, list, list]] = {
    "G01": ("cp01_item_individualizado", [("CONS", "20", "item"), ("EXA", "5", "item"),
                                          ("EXB", "10", "item")], []),
    "G02": ("cp02_somente_guia", [("CONS", None, "guia"), ("EXA", None, "guia")],
            [("G02-C", MAR, "35", None)]),
    "G03": ("cp03_guia_e_itens_reconciliados", [("CONS", "20", "item"), ("EXA", "5", "item"),
                                                ("EXB", "10", "item")],
            [("G03-C", MAR, "35", None)]),
    "G04": ("cp04_guia_divergente", [("CONS", "20", "item"), ("EXA", "5", "item")],
            [("G04-C", MAR, "40", None)]),
    "G05": ("cp05_detalhamento_parcial", [("CONS", "20", "item"), ("EXA", None, None)],
            [("G05-C", MAR, "35", None)]),
    "G06": ("cp06_coparticipacao_zero", [("CONS", "0", "item")], [("G06-C", MAR, "0", None)]),
    "G07": ("cp07_sem_coparticipacao", [("CONS", None, None)], []),
    "G08": ("cp08_estorno_e_ajuste", [("CONS", None, "guia")],
            [("G08-C", MAR, "30", "normal"), ("G08-E", ABR, "-30", "estorno"),
             ("G08-A", ABR, "12", "ajuste")]),
    "G11": ("cp11_multiplos_procedimentos", [("CONS", "15", "item"), ("EXA", "4", "item"),
                                             ("EXB", "6", "item"), ("EXA", "4", "item")], []),
    # valor_pago da ORIGEM: G12 vem líquido de coparticipação (80), G13 antes (100)
    "G12": ("cp12_aprovado_liquido_de_coparticipacao", [("CONS", "20", "item")], []),
    "G13": ("cp13_aprovado_antes_da_coparticipacao", [("CONS", "20", "item")], []),
}
SEMANTICA = {"G12": ("liquido_coparticipacao", Decimal("80.00")),
             "G13": ("antes_coparticipacao", Decimal("100.00"))}

#: valores esperados — calculados à mão (ver docs/COPARTICIPACAO_V1.md §5)
GABARITO = {
    "situacao": {"G02": "guia", "G03": "reconciliada", "G04": "divergente", "G05": "parcial",
                 "G06": "reconciliada", "G08": "guia"},
    # coparticipação consolidada por guia em mar/2026 (o que entra na despesa líquida)
    "copart_guia_mar": {"G01": 35, "G02": 35, "G03": 35, "G04": 40, "G05": 35, "G06": 0, "G07": 0,
                        "G08": 30, "G11": 29, "G12": 20, "G13": 20},
    "bruta_mar": 230 + 150 + 230 + 150 + 150 + 100 + 100 + 100 + 280 + 100 + 100,  # 1690
    "copart_mar": 279,          # Σ copart_guia_mar
    "copart_sem_item_mar": 120,  # G02 35 + G04 40 + G05 15 + G08 30
    "copart_abr": -18,          # G08: estorno −30 + ajuste +12 (sem item na competência)
    "divergentes_mar": 1,       # G04
    # coparticipação por procedimento (só o que foi apurado NO ITEM e é confiável)
    "copart_procedimento_mar": {"CONS": 20 + 20 + 20 + 15 + 20 + 20, "EXA": 5 + 5 + 4 + 4,
                                "EXB": 10 + 10 + 6},  # 115 + 18 + 26 = 159
    # soma ingênua (todos os itens informados 184 + todos os cabeçalhos de mar 175) que o
    # modelo NÃO pode produzir
    "copart_mar_se_somasse_tudo": 184 + 175,
    "copart_tenant_b": 999,
}


def _cadastro(session: Session, tenant_id: str, lin: dict) -> dict:
    def add(obj, rid: str):
        for k, v in lin.items():
            setattr(obj, k, v)
        obj.source_record_id = rid
        session.add(obj)
        return obj

    reg = add(Regiao(tenant_id=tenant_id, cidade="Campinas", uf="SP", macrorregiao="Sudeste"),
              "Campinas/SP")
    esp = add(Especialidade(tenant_id=tenant_id, codigo="CLI", nome="Clínica médica",
                            grupo="clinica"), "CLI")
    # plano SEM percentual de coparticipação: o valor vem apurado da origem, nunca derivado
    pl = add(Plano(tenant_id=tenant_id, codigo="PL-1", nome="Plano Coparticipativo",
                   segmentacao="completo", tem_coparticipacao=True, percentual_coparticipacao=0),
             "PL-1")
    ct = add(Contrato(tenant_id=tenant_id, codigo="CT-1", nome="Contrato CT-1", tipo="Empresarial"),
             "CT-1")
    session.flush()
    add(PlanoContrato(tenant_id=tenant_id, id_contrato=ct.id, id_plano=pl.id), "CT-1/PL-1")
    proc = {c: add(Procedimento(tenant_id=tenant_id, codigo=c, descricao=f"Procedimento {c}",
                                id_especialidade=esp.id, grupo_procedimento=TIPO[c].title(),
                                tipo_atendimento_tipico=TIPO[c]), c) for c in VALOR}
    prest = add(Prestador(tenant_id=tenant_id, codigo="P1", nome_ficticio="Clínica Campinas",
                          tipo_prestador="clinica", id_regiao=reg.id,
                          id_especialidade_principal=esp.id), "P1")
    session.flush()
    return {"add": add, "reg": reg, "esp": esp, "pl": pl, "ct": ct, "proc": proc, "prest": prest}


def _guia(session: Session, tenant_id: str, c: dict, guia: str, itens: list, cabs: list,
          tag: str) -> None:
    add = c["add"]
    b = add(Beneficiario(tenant_id=tenant_id, codigo=f"B-{guia}", sexo="F",
                         data_nascimento=date(1985, 1, 1), faixa_etaria="40-49",
                         id_regiao=c["reg"].id, id_plano=c["pl"].id, id_contrato=c["ct"].id,
                         data_adesao=date(2025, 1, 1), status="ativo"), f"B-{guia}")
    session.flush()
    for n, (pc, cop, gran) in enumerate(itens, start=1):
        bruto = {"data_evento": date(2026, 3, 10), "valor_apresentado": VALOR[pc],
                 "valor_glosado": Decimal(0),
                 "valor_coparticipacao": Decimal(cop) if cop is not None else None,
                 "granularidade_coparticipacao": gran if gran == "guia" else None}
        semantica, pago = SEMANTICA.get(guia, ("antes_coparticipacao", None))
        if pago is not None:
            bruto["valor_pago"] = pago
        r = derive_canonical("evento_assistencial", bruto, semantica)
        add(EventoAssistencial(
            tenant_id=tenant_id, id_beneficiario=b.id, id_prestador=c["prest"].id,
            id_procedimento=c["proc"][pc].id, id_especialidade=c["esp"].id, id_regiao=c["reg"].id,
            id_contrato=c["ct"].id, id_plano=c["pl"].id, data_evento=r["data_evento"],
            competencia=r["competencia"], competencia_apresentacao=r["competencia"],
            tipo_atendimento=TIPO[pc], quantidade=1, numero_guia=guia,
            natureza_lancamento="normal", valor_pago_origem=r["valor_pago_origem"],
            valor_apresentado=r["valor_apresentado"], valor_glosado=r["valor_glosado"],
            valor_pago=r["valor_pago"], valor_coparticipacao=r["valor_coparticipacao"],
            granularidade_coparticipacao=r["granularidade_coparticipacao"], cenario_tag=tag[:40],
        ), f"{guia}-{n}")
    for rid, comp, valor, natureza in cabs:
        add(CoparticipacaoGuia(tenant_id=tenant_id, numero_guia=guia, competencia=comp,
                               valor_coparticipacao=Decimal(valor), natureza_lancamento=natureza),
            rid)


def _tenant(session: Session, tenant_id: str, nome: str):
    bind_tenant(session, tenant_id)
    t = session.get(Tenant, tenant_id)
    if t is None:
        session.add(Tenant(id=tenant_id, name=nome, status="ACTIVE", is_synthetic=True))
    session.flush()
    wipe_dados(session, tenant_id)
    from app.data_platform import synthetic

    return synthetic.start(session, tenant_id)


def run_lab(session: Session, tenant_id: str = TENANT, verbose: bool = True) -> dict:
    session.execute(
        text(
            "INSERT INTO competencias (competencia, ano, mes, mes_nome, trimestre, is_inverno) "
            "SELECT m, extract(year FROM m)::int, extract(month FROM m)::int, "
            "(CAST(:nomes AS text[]))[extract(month FROM m)::int], "
            "(extract(month FROM m)::int - 1) / 3 + 1, extract(month FROM m)::int IN (6, 7, 8) "
            "FROM unnest(CAST(:meses AS date[])) AS m ON CONFLICT DO NOTHING"
        ),
        {"meses": [MAR, ABR], "nomes": [MESES_PT[i] for i in range(1, 13)]},
    )
    from app.data_platform import synthetic

    session.commit()
    out = {}
    for tid, nome, guias in (
        (tenant_id, "Laboratório de Coparticipação (sintético)", GUIAS),
        # mesmo código de guia em outro tenant: nada pode vazar para o primeiro
        (TENANT_B, "Laboratório de Coparticipação B (sintético)",
         {"G01": ("cp10_mesmo_codigo_outro_tenant", [("CONS", None, "guia")],
                  [("G01-C", MAR, "999", None)])}),
    ):
        # uma sessão por tenant: a sessão amarrada a um tenant não troca de tenant
        s = session if tid == tenant_id else Session(bind=session.get_bind())
        try:
            lin = _tenant(s, tid, nome)
            c = _cadastro(s, tid, lin)
            for guia, (tag, itens, cabs) in guias.items():
                _guia(s, tid, c, guia, itens, cabs, tag)
            for m in (MAR, ABR):
                c["add"](Receita(tenant_id=tid, competencia=m, id_plano=c["pl"].id,
                                 quantidade_beneficiarios=len(guias),
                                 receita_contraprestacao=RECEITA), f"{m:%Y-%m}/PL-1")
            s.flush()
            counts = rebuild_aggregations(s, tenant_id=tid)
            synthetic.finish(s, tid, lin, counts=counts, eventos=0,
                             competencia_inicio=MAR, competencia_fim=ABR)
            s.commit()
            out[tid] = counts
        finally:
            if s is not session:
                s.close()
    if verbose:
        print(f"[coparticipacao] {out}", flush=True)
    return out


def main() -> None:
    from app.db.session import AdminSessionLocal

    ap = argparse.ArgumentParser(description="Laboratório de coparticipação item × guia")
    ap.add_argument("--tenant", default=TENANT)
    with AdminSessionLocal() as s:
        run_lab(s, tenant_id=ap.parse_args().tenant)


if __name__ == "__main__":
    main()
