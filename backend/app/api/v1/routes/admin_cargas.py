"""Admin Works2Data — Cargas da landing (somente SUPER_ADMIN).

Pacotes que os extratores deixaram na landing (ex.: MV / DBAPS), identificados pela
operadora (registro ANS). Daqui uma carga nova vira tenant: cria o tenant da operadora, a
fonte de dados e enfileira cadastros + uma competência por vez no pipeline normal.
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.data_platform import landing
from app.db.session import get_db
from app.security.deps import Principal, require_platform
from app.security.errors import ApiError
from app.security.rbac import Perm

router = APIRouter(prefix="/admin/cargas", tags=["Administração Works2Data — Cargas"])
_CARGAS = require_platform(Perm.PLATFORM_TENANTS_MANAGE)


class ConverterIn(BaseModel):
    code: str | None = Field(default=None, max_length=40, description="padrão: o do extrator (ans-<registro>)")
    name: str | None = Field(default=None, max_length=120, description="padrão: nome da operadora")
    plan_code: str = Field(default="ENTERPRISE", max_length=40)


def _pacote(pid: str) -> landing.Pacote:
    try:
        return landing.pacote(pid)
    except landing.LandingError as e:
        raise ApiError("not_found", str(e)) from e


@router.get("", summary="Pacotes na landing, com a operadora e a situação (nova / carregando / carregada)")
def listar(_p: Principal = Depends(_CARGAS), db: Session = Depends(get_db)) -> dict:
    return {"landing_configurada": landing.raiz() is not None,
            "itens": [landing.resumo(db, p) for p in landing.pacotes()]}


@router.get("/{pid}", summary="Detalhe do pacote: big numbers por competência e andamento das cargas")
def detalhe(pid: str, _p: Principal = Depends(_CARGAS), db: Session = Depends(get_db)) -> dict:
    d = landing.detalhe(db, _pacote(pid))
    d["ingestoes"] = landing.ingestoes(db, d["tenant"]["id"]) if d["tenant"] else []
    return d


@router.post("/{pid}/tenant", status_code=202,
             summary="Converte a carga em tenant: cria tenant + fonte e enfileira as cargas")
def converter(pid: str, payload: ConverterIn, tasks: BackgroundTasks, p: Principal = Depends(_CARGAS),
              db: Session = Depends(get_db)) -> dict:
    pac = _pacote(pid)
    if landing.resumo(db, pac)["tenant"] is not None:
        raise ApiError("conflict", "Esta operadora já é um tenant.")
    try:
        t, source_id = landing.criar_tenant(db, pac, code=payload.code, name=payload.name,
                                            plan_code=payload.plan_code, actor=p.actor(), email=p.email)
    except landing.LandingError as e:
        raise ApiError("invalid_request", str(e)) from e
    tasks.add_task(landing.enfileirar, pac, t.id, source_id, p.email)
    return {"tenant": {"id": t.id, "name": t.name}, "source_connection_id": source_id,
            "mensagem": "tenant criado; as cargas estão sendo enfileiradas (cadastros e depois cada competência)"}
