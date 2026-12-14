"""Cabeçalhos de segurança HTTP (T04-S3-B, lacuna a6): em toda resposta, inclusive erros e o
preflight do CORS; Cache-Control: no-store nas respostas de autenticação e nas autenticadas.
Dados SIMULADOS, SQLite em memória (conftest)."""

import pytest
from fastapi.testclient import TestClient

from app.cabecalhos_seguranca import CABECALHOS_SEGURANCA
from app.main import ERRO_INTERNO, app, criar_app
from tests.apoio import chamar, preencher, rotas_api
from tests.conftest import login

ESPERADOS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
}


def _tem_cabecalhos(r) -> None:
    for nome, valor in ESPERADOS.items():
        assert r.headers.get(nome) == valor, (r.request.method, r.request.url.path, r.status_code, nome)


@pytest.mark.essenciais
def test_valores_esperados():
    """Escrito à mão: mudar ou tirar um cabeçalho em app/cabecalhos_seguranca.py quebra aqui."""
    assert {k.lower(): v for k, v in CABECALHOS_SEGURANCA.items()} == ESPERADOS


@pytest.mark.parametrize(("metodo", "caminho"), rotas_api())
@pytest.mark.essenciais
def test_toda_rota_responde_com_cabecalhos_sem_token(client, metodo, caminho):
    r = chamar(client, metodo, preencher(caminho, 1), corpo={})
    _tem_cabecalhos(r)


@pytest.mark.parametrize(("metodo", "caminho"), [("GET", "/usuarios"), ("GET", "/perfis"), ("POST", "/setores")])
def test_respostas_autenticadas_com_cabecalhos_e_sem_cache(client, auth, metodo, caminho):
    r = chamar(client, metodo, caminho, headers=auth("G001"), corpo={"nome_setor": "Cabeçalhos"} if metodo == "POST" else None)
    assert r.status_code in (200, 201), r.text
    _tem_cabecalhos(r)
    assert r.headers["cache-control"] == "no-store"


def test_proibido_403_tambem_tem_cabecalhos(client, auth):
    r = client.get("/usuarios", headers=auth("T001"))
    assert r.status_code == 403
    _tem_cabecalhos(r)
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("senha", "status"),
    [("senha-de-teste-123", 200), ("senha-errada-999", 401)],
)
@pytest.mark.essenciais
def test_login_sem_cache(client, senha, status):
    r = login(client, "G001", senha)
    assert r.status_code == status
    _tem_cabecalhos(r)
    assert r.headers["cache-control"] == "no-store"


def test_login_invalido_422_e_bloqueado_429_sem_cache(client):
    r = client.post("/auth/login", json={"login": "G001"})
    assert r.status_code == 422
    assert r.headers["cache-control"] == "no-store"
    for _ in range(5):
        login(client, "G001", "senha-errada-999")
    r = login(client, "G001")
    assert r.status_code == 429
    _tem_cabecalhos(r)
    assert r.headers["cache-control"] == "no-store"
    assert "retry-after" in r.headers


def test_health_tem_cabecalhos_e_pode_ter_cache(client):
    r = client.get("/health")
    assert r.status_code == 200
    _tem_cabecalhos(r)
    assert "no-store" not in r.headers.get("cache-control", "")


def test_caminho_inexistente_e_metodo_errado(client):
    _tem_cabecalhos(client.get("/nao-existe"))
    r = client.delete("/usuarios/1")
    assert r.status_code == 405
    _tem_cabecalhos(r)


@pytest.mark.essenciais
def test_corpo_grande_413_tem_cabecalhos(client, auth):
    r = client.post("/setores", content=b"{" + b" " * (1024 * 1024 + 10) + b"}", headers=auth("G001") | {"Content-Type": "application/json"})
    assert r.status_code == 413
    _tem_cabecalhos(r)


@pytest.mark.essenciais
def test_erro_500_tem_cabecalhos(session_factory, auth, monkeypatch):
    from app.database import get_db

    def _quebra(*_a, **_k):
        raise RuntimeError("falha simulada")

    monkeypatch.setattr("app.routers.setores._nome_em_uso", _quebra)

    def _db():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    try:
        r = TestClient(app, raise_server_exceptions=False).post("/setores", json={"nome_setor": "X"}, headers=auth("G001"))
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 500 and r.json() == {"detail": ERRO_INTERNO}
    _tem_cabecalhos(r)
    assert r.headers["cache-control"] == "no-store"


def test_documentacao_tem_cabecalhos(client):
    for caminho in ("/docs", "/openapi.json"):
        _tem_cabecalhos(client.get(caminho))


def test_preflight_do_cors_tem_cabecalhos(monkeypatch):
    monkeypatch.setenv("CORS_ORIGENS", "http://localhost:5173")
    with TestClient(criar_app()) as c:
        r = c.options(
            "/auth/login",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
        )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    _tem_cabecalhos(r)
