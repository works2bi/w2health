"""Landing: pacotes que os extratores deixaram para a plataforma (ex.: MV / DBAPS).

O extrator roda na infraestrutura que alcança a base do cliente e grava, por operadora:

    <landing>/<tenant>/<fonte>/<execução>/
        manifest.json      contagens, sha256 e big numbers por competência (gravado POR ÚLTIMO:
                           sem ele o pacote está incompleto e não aparece)
        operadora.json     identificação da operadora (nome, razão social, CNPJ, registro ANS)
        cadastros/*.csv
        competencia=AAAA-MM/*.csv

Esta camada só LÊ a landing (montada somente leitura) e, na conversão, cria o tenant da
operadora (registro ANS único), a fonte de dados e enfileira as cargas pelo caminho normal do
pipeline (`receive_package`: validação de arquivo → RAW → fila → worker → DQ → Silver → Gold).
Ordem: cadastros primeiro, depois uma competência por vez — o worker consome em ordem.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.data_platform import onboarding
from app.data_platform.runner import FileLimits, receive_package
from app.db.tenant_scope import bind_tenant
from app.models import IngestionRun, PipelineJob, SourceConnection, Tenant
from app.saas import audit
from app.saas import tenants as tenants_svc

log = logging.getLogger(__name__)

#: fontes que sabem gerar pacote de landing -> (mapping, nome da fonte no tenant)
FONTES = {"mv_dbaps": ("mv_dbaps", "MV Soul (DBAPS)")}
#: arquivos de cada competência que entram no pipeline (o resto é só exibição/conferência)
_ENTIDADES_COMPETENCIA = ("eventos.csv", "receitas_reconhecidas.csv", "faturas.csv")
_ID = re.compile(r"^(?P<tenant>[a-z0-9][a-z0-9-]{1,38}[a-z0-9]):(?P<fonte>[a-z_]+):(?P<execucao>\d{8}T\d{6}Z)$")
#: um pacote mensal do MV passa de 50 MB (limite do upload pela tela): a landing é confiável
#: (escrita pelo extrator, não pelo navegador), mas segue com teto e as mesmas validações.
_LIMITE = 1024 * 1024 * 1024


class LandingError(ValueError):
    pass


@dataclass
class Pacote:
    id: str
    pasta: Path
    manifest: dict
    operadora: dict

    @property
    def fonte(self) -> str:
        return self.pasta.parent.name

    def competencias(self) -> list[str]:
        return [c["competencia"] for c in self.manifest.get("competencias", [])]


def raiz() -> Path | None:
    d = get_settings().landing_dir
    return Path(d) if d else None


def _ler(pasta: Path) -> Pacote | None:
    mf, op = pasta / "manifest.json", pasta / "operadora.json"
    if not mf.is_file():
        return None  # extração em andamento
    try:
        manifest = json.loads(mf.read_text(encoding="utf-8"))
        operadora = json.loads(op.read_text(encoding="utf-8")) if op.is_file() else manifest.get("operadora") or {}
    except (OSError, json.JSONDecodeError):
        log.warning("landing.manifest_invalido", extra={"pasta": str(pasta)})
        return None
    tenant, fonte, execucao = pasta.parent.parent.name, pasta.parent.name, pasta.name
    pid = f"{tenant}:{fonte}:{execucao}"
    if not _ID.match(pid) or fonte not in FONTES:
        return None
    return Pacote(pid, pasta, manifest, operadora)


def pacotes() -> list[Pacote]:
    r = raiz()
    if r is None or not r.is_dir():
        return []
    out = [p for pasta in r.glob("*/*/*") if pasta.is_dir() and (p := _ler(pasta))]
    return sorted(out, key=lambda p: p.id.rsplit(":", 1)[1], reverse=True)


def pacote(pid: str) -> Pacote:
    m = _ID.match(pid or "")
    r = raiz()
    if not m or r is None:
        raise LandingError("pacote inválido")
    p = _ler(r / m["tenant"] / m["fonte"] / m["execucao"])  # caminho só de partes validadas
    if p is None:
        raise LandingError("pacote não encontrado ou incompleto")
    return p


def _totais(p: Pacote) -> dict:
    soma: dict[str, Decimal] = {}
    for c in p.manifest.get("competencias", []):
        for k, v in (c.get("bignumbers") or {}).items():
            if k in ("faturamento_emitido", "receita_contraprestacao", "contas_apresentado",
                     "contas_pago", "glosa", "coparticipacao", "linhas_contas"):
                soma[k] = soma.get(k, Decimal(0)) + Decimal(v or 0)
    return {k: float(v) for k, v in soma.items()}


def _situacao(db: Session, p: Pacote) -> dict:
    """Tenant da operadora (pelo registro ANS) e andamento das cargas dele."""
    ans = str(p.operadora.get("registro_ans") or "")
    t = db.execute(select(Tenant).where(Tenant.registro_ans == ans)).scalar_one_or_none() if ans else None
    if t is None:
        return {"tenant": None, "status": "NOVA", "jobs": {}}
    jobs = dict(db.execute(select(PipelineJob.status, func.count()).where(PipelineJob.tenant_id == t.id)
                           .group_by(PipelineJob.status)).all())
    if not jobs:
        status = "TENANT_SEM_CARGA"
    elif jobs.get("QUEUED") or jobs.get("RUNNING"):
        status = "CARREGANDO"
    elif jobs.get("FAILED"):
        status = "COM_FALHA"
    else:
        status = "CARREGADA"
    return {"tenant": {"id": t.id, "name": t.name}, "status": status, "jobs": jobs}


def resumo(db: Session, p: Pacote) -> dict:
    comps = p.competencias()
    return {
        "id": p.id, "fonte": p.fonte, "execucao": p.manifest.get("execucao"),
        "versao_extrator": p.manifest.get("versao"),
        "operadora": {k: p.operadora.get(k) for k in ("nome", "razao_social", "cnpj", "registro_ans", "uf",
                                                      "porte", "tipo_operadora")},
        "tenant_sugerido": p.manifest.get("tenant"),
        "de": comps[0] if comps else None, "ate": comps[-1] if comps else None,
        "competencias": len(comps), "segundos_extracao": p.manifest.get("segundos"),
        "totais": _totais(p), **_situacao(db, p),
    }


def detalhe(db: Session, p: Pacote) -> dict:
    return {**resumo(db, p),
            "bignumbers": [{"competencia": c["competencia"], **c.get("bignumbers", {})}
                           for c in p.manifest.get("competencias", [])],
            "cadastros": p.manifest.get("cadastros") or []}


# ------------------------------------------------------------------ conversão em tenant
def criar_tenant(db: Session, p: Pacote, *, code: str | None, name: str | None, plan_code: str,
                 actor: audit.Actor, email: str) -> tuple[Tenant, int]:
    """Cria o tenant da operadora e a fonte de dados. Não enfileira nada (ver `enfileirar`)."""
    op = p.operadora
    ans = str(op.get("registro_ans") or "")
    if not ans:
        raise LandingError("pacote sem registro ANS da operadora (operadora.json)")
    try:
        t = tenants_svc.create(db, code=code or p.manifest.get("tenant") or f"ans-{ans}",
                               name=(name or op.get("nome") or "")[:120], legal_name=op.get("razao_social"),
                               plan_code=plan_code, registro_ans=ans, cnpj=op.get("cnpj"))
    except tenants_svc.TenantError as e:
        raise LandingError(str(e)) from e
    audit.add(db, "tenant.created", actor=actor, tenant_id=t.id, entity_type="tenant", entity_id=t.id,
              details={"origem": "landing", "pacote": p.id, "registro_ans": ans, "plano": plan_code})
    db.commit()

    mapping_id, nome_fonte = FONTES[p.fonte]
    s = Session(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    try:
        bind_tenant(s, t.id)
        c = SourceConnection(tenant_id=t.id, name=nome_fonte, source_type="FILE", source_system=p.fonte,
                             configuration={"mapping_id": mapping_id, "mapping_version": 1,
                                            "description": "pacotes do extrator via landing"})
        s.add(c)
        s.flush()
        onboarding.advance(s, t.id, "SOURCE_REGISTERED", by=email)
        audit.add(s, "integration.source_created", actor=actor, tenant_id=t.id,
                  entity_type="source_connection", entity_id=c.id,
                  details={"tipo": "FILE", "source_system": p.fonte, "mapping": mapping_id, "origem": "landing"})
        s.commit()
        return t, c.id
    finally:
        s.close()


def _arquivos(pasta: Path, nomes: tuple[str, ...] | None = None) -> dict[str, bytes]:
    return {a.name: a.read_bytes() for a in sorted(pasta.glob("*.csv"))
            if nomes is None or a.name in nomes}


def enfileirar(p: Pacote, tenant_id: str, source_id: int, email: str) -> list[dict]:
    """Cadastros e depois cada competência, em ordem: cada pacote vira uma ingestão na fila.
    Roda fora da requisição (tarefa em segundo plano): ler e validar 35 meses leva minutos."""
    lim = FileLimits(max_bytes=_LIMITE, max_files=20, max_rows=5_000_000)
    lotes = [("cadastros", p.pasta / "cadastros", None)]
    lotes += [(c, p.pasta / f"competencia={c}", _ENTIDADES_COMPETENCIA) for c in p.competencias()]
    out = []
    for nome, pasta, nomes in lotes:
        files = _arquivos(pasta, nomes) if pasta.is_dir() else {}
        if not files:
            continue
        r = receive_package(tenant_id=tenant_id, source_connection_id=source_id, files=files,
                            triggered_by=email, max_bytes=_LIMITE, max_files=20, limits=lim)
        out.append({"lote": nome, "status": r.status, "job_id": r.job_id})
        log.info("landing.enfileirado", extra={"pacote": p.id, "lote": nome, "status": r.status})
        del files
    return out


def ingestoes(db: Session, tenant_id: str) -> list[dict]:
    """Andamento das cargas do tenant (uma linha por ingestão), para a tela de cargas.
    Ingestões são dado do tenant (RLS): leitura numa sessão amarrada a ele."""
    jobs = {j.ingestion_run_id: j for j in db.execute(
        select(PipelineJob).where(PipelineJob.tenant_id == tenant_id)).scalars()}
    s = Session(bind=db.get_bind(), autoflush=False, expire_on_commit=False)
    try:
        bind_tenant(s, tenant_id)
        runs = s.execute(select(IngestionRun).where(IngestionRun.tenant_id == tenant_id)
                         .order_by(IngestionRun.id)).scalars().all()
        out = []
        for r in runs:
            j = jobs.get(r.id)
            out.append({
                "id": r.id, "status": r.status, "stage": r.stage, "job": j.status if j else None,
                "erro": (j.last_error or "")[:300] if j and j.last_error else None,
                "recebidas": r.records_received, "validas": r.records_valid, "rejeitadas": r.records_rejected,
                "competencia_inicio": r.competencia_inicio and r.competencia_inicio.isoformat(),
                "competencia_fim": r.competencia_fim and r.competencia_fim.isoformat(),
                "falha": r.error_message or (r.error_summary or {}).get("bloqueios"),
            })
        return out
    finally:
        s.close()
