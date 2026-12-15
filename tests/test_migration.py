"""Garante que a migration-documentação 0001 continua igual aos modelos (SQLite em memória).
Compara só as tabelas que a 0001 documenta (perfis, usuarios); os modelos de ativos e
telemetria da S2-A não têm migration (ponto em aberto: adoção do Alembic pelo grupo)."""

import importlib.util
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine

from app.database import Base

TABELAS_0001 = {"perfis", "usuarios"}
MIGRATION = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0001_criar_perfis_usuarios.py"


def test_migration_0001_espelha_models():
    spec = importlib.util.spec_from_file_location("migration_0001", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        contexto = MigrationContext.configure(
            conn,
            opts={"include_object": lambda _obj, name, type_, *_: type_ != "table" or name in TABELAS_0001},
        )
        diff = compare_metadata(contexto, Base.metadata)
    assert diff == []
