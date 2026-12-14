"""Base declarativa e sessão do SQLAlchemy 2.x (MySQL via pymysql, SSL obrigatório).
O engine é criado só no primeiro uso; os testes substituem get_db e nunca chegam aqui."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_database_url, get_db_ssl_ca


class Base(DeclarativeBase):
    pass


def create_db_engine(**kwargs) -> Engine:
    """Engine com SSL verificando o certificado do servidor (CA de DB_SSL_CA)."""
    return create_engine(
        get_database_url(),
        connect_args={"ssl": {"ca": get_db_ssl_ca()}},
        pool_pre_ping=True,
        # Mensagens de erro e logs do SQLAlchemy sem os VALORES dos parâmetros (senha_hash,
        # e-mail etc.): só o SQL com marcadores.
        hide_parameters=True,
        **kwargs,
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=create_db_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Dependência FastAPI: uma sessão por requisição (substituída nos testes)."""
    with get_sessionmaker()() as session:
        yield session
