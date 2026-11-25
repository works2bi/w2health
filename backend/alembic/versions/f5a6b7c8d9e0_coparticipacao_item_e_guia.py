"""Coparticipação por ITEM e por GUIA — fato complementar da guia.

Aditiva (nenhuma linha apagada ou recalculada):

* `coparticipacoes_guia` — coparticipação já apurada pela origem no nível da GUIA (sem
  procedimento). Data plane, RLS `tenant_isolation`. Chave: tenant + conexão + registro de
  origem; ajustes e estornos são lançamentos próprios;
* `eventos_assistenciais.granularidade_coparticipacao` — `item` (valor apurado no item,
  inclusive zero) | `guia` (o item não traz coparticipação: ela está na guia) | nulo (não
  informado; linhas anteriores ficam nulas e seguem como antes);
* índice de eventos por guia (precedência guia × item na Gold);
* `agg_sinistralidade_competencia`: `coparticipacao_sem_item` e
  `guias_coparticipacao_divergentes` (cobertura do detalhamento por procedimento).

Ver docs/COPARTICIPACAO_V1.md.

Revision ID: f5a6b7c8d9e0
Revises: a9b8c7d6e5f4
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f5a6b7c8d9e0"
down_revision: str | None = "a9b8c7d6e5f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLE_RE = re.compile(r"^[a-z_][a-z0-9_]{2,62}$")
_EXPR = "tenant_id = current_setting('app.tenant_id', true)"
NEW_DATA_PLANE_TABLES = ("coparticipacoes_guia",)
_T = NEW_DATA_PLANE_TABLES[0]
_EV = "eventos_assistenciais"
_AGG = "agg_sinistralidade_competencia"


def _role(env: str, default: str) -> str:
    r = os.environ.get(env, default)
    if not _ROLE_RE.match(r):
        raise RuntimeError(f"{env} inválido")
    return r


def _existe(role: str) -> bool:
    return bool(op.get_bind().exec_driver_sql(f"SELECT 1 FROM pg_roles WHERE rolname = '{role}'").first())


def upgrade() -> None:
    op.create_table(
        _T,
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("tenant_id", sa.String(40), nullable=False),
        sa.Column("numero_guia", sa.String(60), nullable=False),
        sa.Column("competencia", sa.Date(), nullable=False),
        sa.Column("valor_coparticipacao", sa.Numeric(14, 2), nullable=False),
        sa.Column("natureza_lancamento", sa.String(14), nullable=True),
        sa.Column("source_system", sa.String(60), nullable=True),
        sa.Column("source_connection_id", sa.Integer(), nullable=True),
        sa.Column("ingestion_run_id", sa.BigInteger(), nullable=True),
        sa.Column("source_record_id", sa.String(120), nullable=True),
        sa.PrimaryKeyConstraint("id", name=f"pk_{_T}"),
    )
    op.create_index(f"ix_{_T}_tenant_id", _T, ["tenant_id"])
    op.create_index("ix_copguia_tenant_competencia", _T, ["tenant_id", "competencia"])
    op.create_index("ix_copguia_tenant_fonte_guia", _T, ["tenant_id", "source_connection_id", "numero_guia"])
    op.create_index("uq_copguia_tenant_fonte_registro", _T,
                    ["tenant_id", "source_connection_id", "source_record_id"], unique=True,
                    postgresql_where=sa.text("source_record_id IS NOT NULL"))

    op.add_column(_EV, sa.Column("granularidade_coparticipacao", sa.String(5), nullable=True))
    op.create_index("ix_eventos_tenant_fonte_guia", _EV, ["tenant_id", "source_connection_id", "numero_guia"],
                    postgresql_where=sa.text("numero_guia IS NOT NULL"))

    op.add_column(_AGG, sa.Column("coparticipacao_sem_item", sa.Numeric(18, 2), nullable=False,
                                  server_default="0"))
    op.alter_column(_AGG, "coparticipacao_sem_item", server_default=None)
    op.add_column(_AGG, sa.Column("guias_coparticipacao_divergentes", sa.Integer(), nullable=False,
                                  server_default="0"))
    op.alter_column(_AGG, "guias_coparticipacao_divergentes", server_default=None)

    app = _role("APP_DB_ROLE", "w2health_app")
    pipe = _role("PIPELINE_DB_ROLE", "w2health_pipeline")
    op.execute(f"ALTER TABLE {_T} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_T} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {_T}")
    op.execute(f"CREATE POLICY tenant_isolation ON {_T} USING ({_EXPR}) WITH CHECK ({_EXPR})")
    if _existe(app):
        op.execute(f"GRANT SELECT ON {_T} TO {app}")
    if _existe(pipe):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_T} TO {pipe}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {_T}_id_seq TO {pipe}")


def downgrade() -> None:
    op.drop_column(_AGG, "guias_coparticipacao_divergentes")
    op.drop_column(_AGG, "coparticipacao_sem_item")
    op.drop_index("ix_eventos_tenant_fonte_guia", table_name=_EV)
    op.drop_column(_EV, "granularidade_coparticipacao")
    op.drop_table(_T)
