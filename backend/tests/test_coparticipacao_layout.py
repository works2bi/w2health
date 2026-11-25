"""Coparticipação V1 — layout do integrador: exemplos válidos e inválidos (sem banco).

Os CSVs de `data_platform/examples/layout_v1/` passam pelo MESMO caminho do pipeline até o
gate de qualidade: mapping `generic_operator` v2 → derivação canônica → Data Quality.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

from app.data_platform import quality
from app.data_platform.canonical import ENTITIES, LOAD_ORDER
from app.data_platform.mapping import MappingError, apply_entity, load_mapping_file, parse_mapping
from app.data_platform.paths import data_platform_dir
from app.data_platform.silver import derive_canonical

DP = Path(data_platform_dir())
EX = DP / "examples" / "layout_v1"
#: cadastro "já carregado" usado pelos exemplos
EXISTENTES = {"beneficiario": {f"BEN-0001{i:02d}" for i in range(1, 6)},
              "prestador": {"PR-0001", "PR-0002"}, "procedimento": {"P-1001", "P-2001", "P-2002"}}


def _mapping(semantica: str | None = None):
    m = load_mapping_file(DP / "mappings" / "generic_operator_v2.yaml")
    if semantica is None:
        return m
    import yaml

    doc = yaml.safe_load((DP / "mappings" / "generic_operator_v2.yaml").read_text(encoding="utf-8"))
    doc["financeiro"] = {"valor_pago": semantica}
    return parse_mapping(doc)


def _avaliar(arquivos: dict[str, Path], semantica: str | None = None, guias_persistidas=None):
    m = _mapping(semantica)
    results = {}
    for fonte, path in arquivos.items():
        leitor = csv.reader(io.StringIO(path.read_text(encoding="utf-8")), delimiter=";")
        cab, *linhas = list(leitor)
        em = m.by_source(fonte)
        res = apply_entity(m, em, [dict(zip(cab, linha, strict=True)) for linha in linhas], cab)
        for mr in res.rows:
            mr.values = derive_canonical(em.target_entity, mr.values, m.semantica_valor_pago)
        results[em.target_entity] = res
    existentes = {**{k: set(v) for k, v in EXISTENTES.items()}, "_guias": guias_persistidas or {}}
    rep = quality.evaluate(m, results, set(arquivos), existentes,
                           {e: ENTITIES[e].business_key for e in LOAD_ORDER}, LOAD_ORDER)
    return rep, results


def _regras(rep, *, sem_ausencia=True) -> dict[tuple[str, str], int]:
    return {(f.rule_id, f.severity): f.failed for f in rep.findings
            if not (sem_ausencia and f.rule_id in ("arquivo_obrigatorio_ausente", "arquivo_opcional_ausente"))
            and f.severity != quality.INFO}


def test_exemplos_validos_passam_no_gate():
    rep, res = _avaliar({"eventos": EX / "eventos_coparticipacao.csv",
                         "coparticipacoes_guia": EX / "coparticipacoes_guia.csv"})
    r = _regras(rep)
    assert not [k for k in r if k[1] == quality.ERROR], r
    # estorno/ajuste da G-0002 caem em abr; os itens estão em mar — aviso, não erro
    assert r == {("coparticipacao_competencia_divergente", "WARNING"): 2}
    infos = {f.rule_id for f in rep.findings if f.severity == quality.INFO}
    assert "coparticipacao_guia_parcial" in infos  # G-0003
    ev = {mr.values["source_record_id"]: mr.values for mr in res["evento_assistencial"].rows}
    assert ev["IT-0004"]["granularidade_coparticipacao"] == "guia"
    assert ev["IT-0007"]["granularidade_coparticipacao"] is None      # não informada
    assert ev["IT-0008"]["granularidade_coparticipacao"] == "item"    # zero informado
    assert ev["IT-0006"]["granularidade_coparticipacao"] == "item"    # vazio + valor = item


def test_exemplos_invalidos_sao_barrados():
    rep, _ = _avaliar({"eventos": EX / "invalidos" / "eventos_coparticipacao.csv",
                       "coparticipacoes_guia": EX / "invalidos" / "coparticipacoes_guia.csv"},
                      guias_persistidas={"G-0001": set()})
    r = _regras(rep)
    esperadas = {
        ("granularidade_coparticipacao_incoerente", "ERROR"),   # IT-9001: 'guia' com valor no item
        ("semantica_valor_pago_divergente", "ERROR"),           # IT-9002: vl_pago líquido, mapping "antes"
        ("mapping_invalido", "ERROR"),                          # IT-9003 'procedimento'; COP-9003; COP-9004
        ("coparticipacao_guia_inexistente", "ERROR"),           # COP-9001
        ("valor_negativo", "ERROR"),                            # COP-9002
    }
    assert esperadas <= set(r), r
    assert rep.blocked  # max_rejected_ratio 0: nada é promovido


def test_semantica_liquida_declarada_aceita_e_normaliza(tmp_path):
    """Com `financeiro.valor_pago: liquido_coparticipacao`, o IT-9002 (80 = 100 − 20) é
    coerente: vira aprovado 100 (`ajustado`) e a despesa líquida continua 80."""
    p = tmp_path / "eventos.csv"
    linhas = (EX / "invalidos" / "eventos_coparticipacao.csv").read_text(encoding="utf-8").splitlines()
    p.write_text("\n".join([linhas[0], linhas[2]]) + "\n", encoding="utf-8")
    rep, res = _avaliar({"eventos": p}, semantica="liquido_coparticipacao")
    assert not [k for k in _regras(rep) if k[1] == quality.ERROR]
    v = res["evento_assistencial"].rows[0].values
    assert (float(v["valor_pago"]), v["valor_pago_origem"]) == (100.0, "ajustado")
    assert float(v["valor_apresentado"] - v["valor_glosado"] - v["valor_coparticipacao"]) == 80.0


def test_semantica_invalida_no_mapping():
    import yaml

    doc = yaml.safe_load((DP / "mappings" / "generic_operator_v2.yaml").read_text(encoding="utf-8"))
    doc["financeiro"] = {"valor_pago": "liquido_de_tudo"}
    with pytest.raises(MappingError):
        parse_mapping(doc)
    doc["financeiro"] = {"percentual_coparticipacao": 0.3}
    with pytest.raises(MappingError):
        parse_mapping(doc)
