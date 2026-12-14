"""Fixtures: SQLite em memória por teste. Nunca conecta ao banco real (Aiven)."""

import os
import secrets

# Antes de importar a app: remove qualquer configuração real de banco do ambiente e usa
# uma chave JWT aleatória gerada só para esta execução de testes.
os.environ.pop("DATABASE_URL", None)
os.environ.pop("DB_SSL_CA", None)
os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(32)
os.environ["JWT_EXPIRE_MINUTES"] = "15"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, null  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Perfil, PerfilNome, Usuario  # noqa: E402
from app.security import hash_password  # noqa: E402

SENHA_TESTE = "senha-de-teste-123"  # valor fictício, só para os testes


def _usuario(perfil: Perfil, matricula: str, email: str, senha_hash: str, **extra) -> Usuario:
    return Usuario(
        perfil_id=perfil.id_perfil,
        matricula=matricula,
        nome_usuario=f"Usuário {matricula}",
        cargo="Cargo de teste",
        email_usuario=email,
        senha_hash=senha_hash,
        **extra,
    )


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    senha_hash = hash_password(SENHA_TESTE)
    with TestingSession() as s:
        # Seeds de perfil: SOMENTE aqui, no SQLite em memória dos testes.
        perfis = {p: Perfil(nome_perfil=p.value) for p in PerfilNome}
        s.add_all(perfis.values())
        s.flush()
        s.add_all(
            [
                _usuario(perfis[PerfilNome.GERENTE], "G001", "gerente@teste.local", senha_hash),
                _usuario(perfis[PerfilNome.TECNICO], "T001", "tecnico@teste.local", senha_hash),
                _usuario(perfis[PerfilNome.GERENTE], "I001", "inativo@teste.local", senha_hash, ativo=False),
                # null() grava NULL de fato (com None o ORM aplicaria o default=True).
                _usuario(perfis[PerfilNome.GERENTE], "N001", "ativo-nulo@teste.local", senha_hash, ativo=null()),
            ]
        )
        s.commit()

    def _override_get_db():
        with TestingSession() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    engine.dispose()


def login(client: TestClient, identificador: str, password: str = SENHA_TESTE):
    return client.post("/auth/login", json={"login": identificador, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
