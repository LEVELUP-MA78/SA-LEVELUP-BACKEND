"""cria perfis e usuarios (login e RBAC básico, T04-S1-B) — DOCUMENTAÇÃO

ATENÇÃO: esta migration DUPLICA o CREATE TABLE de perfis e usuarios do script SQL do
grupo (fonte de verdade). Ela existe só para documentar o mapeamento ORM ↔ schema.
- NÃO rode `alembic upgrade` no banco do Aiven: as tabelas já são criadas pelo script
  do grupo e o upgrade falharia com "table already exists".
- Se o grupo adotar o Alembic depois, o banco existente deve ser marcado com
  `alembic stamp 0001` (não executa DDL). Decisão pendente (ponto em aberto).

Revision ID: 0001
Revises:
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "perfis",
        sa.Column("id_perfil", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("nome_perfil", sa.String(length=50), nullable=False, unique=True),
        sa.Column("descricao_perfil", sa.Text(), nullable=True),
    )
    op.create_table(
        "usuarios",
        sa.Column("id_usuario", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "perfil_id",
            sa.Integer(),
            sa.ForeignKey("perfis.id_perfil", ondelete="RESTRICT", onupdate="CASCADE"),
            nullable=False,
        ),
        sa.Column("matricula", sa.String(length=20), nullable=False, unique=True),
        sa.Column("nome_usuario", sa.String(length=100), nullable=False),
        sa.Column("cargo", sa.String(length=60), nullable=False),
        sa.Column(
            "turno",
            sa.Enum("1º Turno", "2º Turno", "3º Turno", "Administrativo", name="turno"),
            nullable=True,
            server_default="Administrativo",
        ),
        sa.Column("email_usuario", sa.String(length=100), nullable=False, unique=True),
        sa.Column("senha_hash", sa.String(length=255), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=True, server_default=sa.true()),
        sa.Column(
            "criado_em",
            sa.TIMESTAMP(),
            nullable=True,
            server_default=sa.func.current_timestamp(),
        ),
    )


def downgrade() -> None:
    op.drop_table("usuarios")
    op.drop_table("perfis")
