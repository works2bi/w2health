"""Tenant = operadora: registro ANS único por tenant.

O registro ANS (`DBAMV.MULTI_EMPRESAS_MV_SAUDE.NR_ANS` no MV) identifica a operadora e não se
repete. Cada tenant guarda o seu (`tenants.registro_ans`, único quando informado): uma
operadora nunca vira dois tenants e dois tenants nunca dividem uma operadora. O isolamento
dos dados continua pelo `tenant_id` + RLS de todas as tabelas do data plane.

Revision ID: a2b3c4d5e6f7
Revises: f5a6b7c8d9e0
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a2b3c4d5e6f7"
down_revision: str | None = "f5a6b7c8d9e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("registro_ans", sa.String(10), nullable=True))
    op.add_column("tenants", sa.Column("cnpj", sa.String(14), nullable=True))
    op.create_index("uq_tenants_registro_ans", "tenants", ["registro_ans"], unique=True,
                    postgresql_where=sa.text("registro_ans IS NOT NULL"))
    op.create_check_constraint("ck_tenants_registro_ans_numerico", "tenants", "registro_ans ~ '^[0-9]{6}$'")


def downgrade() -> None:
    op.drop_constraint("ck_tenants_registro_ans_numerico", "tenants", type_="check")
    op.drop_index("uq_tenants_registro_ans", table_name="tenants")
    op.drop_column("tenants", "cnpj")
    op.drop_column("tenants", "registro_ans")
