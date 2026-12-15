"""Fixtures: SQLite em memória por teste. Nunca conecta ao banco real (Aiven).
O trigger trg_alerta_nivel_reservatorio do MySQL NÃO existe no SQLite: os testes não
dependem dele (a API não grava telemetria nem alarmes)."""

import functools
import os
import secrets

# Antes de importar a app: remove qualquer configuração real de banco do ambiente e usa
# uma chave JWT aleatória gerada só para esta execução de testes.
os.environ.pop("DATABASE_URL", None)
os.environ.pop("DB_SSL_CA", None)
for _var in ("LOGIN_MAX_FALHAS", "LOGIN_JANELA_SEGUNDOS", "CORS_ORIGENS", "API_DOCS_HABILITADA"):
    os.environ.pop(_var, None)  # os testes usam os padrões do código
os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(32)
os.environ["JWT_EXPIRE_MINUTES"] = "15"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, null, select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.config import get_login_janela_segundos, get_login_max_falhas  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.limite_login import LimitadorLogin, obter_limitador  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Perfil, PerfilNome, Usuario  # noqa: E402
from app.security import create_access_token, hash_password  # noqa: E402

SENHA_TESTE = "senha-de-teste-123"  # valor fictício, só para os testes


@functools.cache
def _hash_senha_teste() -> str:
    """bcrypt do seed calculado UMA vez por execução (T04-S3-B): era ~0,2 s por teste e
    dominava o tempo da suíte. O login continua pagando o bcrypt de verificação normalmente."""
    return hash_password(SENHA_TESTE)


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
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    senha_hash = _hash_senha_teste()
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
                _usuario(perfis[PerfilNome.COORDENADOR], "C001", "coordenador@teste.local", senha_hash),
                _usuario(perfis[PerfilNome.SUPERVISOR], "S001", "supervisor@teste.local", senha_hash),
            ]
        )
        s.commit()

    yield TestingSession
    engine.dispose()


@pytest.fixture
def client(session_factory):
    def _override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    # Limitador de login novo a cada teste: as falhas de um teste não bloqueiam o próximo.
    limitador = LimitadorLogin(get_login_max_falhas(), get_login_janela_segundos())
    app.dependency_overrides[obter_limitador] = lambda: limitador
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth(session_factory):
    """auth("G001") -> cabeçalho Bearer do usuário semeado. Emite o JWT direto (o login
    já é testado em test_auth.py), para não pagar o bcrypt do login em cada teste."""

    def _auth(matricula: str) -> dict:
        with session_factory() as s:
            u = s.scalar(select(Usuario).where(Usuario.matricula == matricula))
            token, _ = create_access_token(u.id_usuario, u.perfil.nome_perfil)
        return bearer(token)

    return _auth


def login(client: TestClient, identificador: str, password: str = SENHA_TESTE):
    return client.post("/auth/login", json={"login": identificador, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
