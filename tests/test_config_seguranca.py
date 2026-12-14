"""Revisão de configuração de segurança (T04-S3-A, passo 5): chave JWT, expiração e
algoritmo, CORS, exposição da documentação e SQL só via ORM/parâmetros."""

import pathlib
import re
import secrets

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import (
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES_MAXIMO,
    JWT_EXPIRE_MINUTES_PADRAO,
    validar_configuracao,
    validar_jwt_secret_key,
)
from app.main import criar_app
from app.security import create_access_token, decode_access_token


# ---------------------------------------------------------------------------
# Chave JWT: ausente, curta ou de exemplo impede a API de subir
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "chave",
    [
        None,
        "",
        "segredo",
        "x" * 31,
        "a" * 64,  # comprida, mas repetitiva
        "changeme-changeme-changeme-changeme-123",
        "your-256-bit-secret-your-256-bit-secret",
        "exemplo-de-chave-jwt-para-o-env-exemplo-0123",
    ],
)
def test_chave_jwt_fraca_e_recusada_sem_ecoar_o_valor(chave):
    with pytest.raises(RuntimeError) as erro:
        validar_jwt_secret_key(chave)
    if chave:
        assert chave not in str(erro.value)


def test_chave_jwt_forte_e_aceita():
    validar_jwt_secret_key(secrets.token_urlsafe(32))


@pytest.mark.essenciais
def test_api_nao_sobe_com_chave_fraca(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "segredo")
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        with TestClient(criar_app()):
            pass


def test_api_nao_sobe_sem_chave(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY")
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        with TestClient(criar_app()):
            pass


def test_configuracao_dos_testes_e_valida():
    validar_configuracao()  # a mesma checagem que roda na subida


@pytest.mark.parametrize("valor", ["0", "-5", "quinze"])
def test_expiracao_invalida_impede_a_subida(monkeypatch, valor):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", valor)
    with pytest.raises(RuntimeError, match="JWT_EXPIRE_MINUTES"):
        validar_configuracao()


@pytest.mark.parametrize("valor", ["61", "1440", "525600", "99999999999"])
@pytest.mark.essenciais
def test_expiracao_acima_do_teto_impede_a_subida(monkeypatch, valor):
    """T04-S3-B (lacuna a2): sem revogação de token, expiração longa é recusada na subida."""
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", valor)
    with pytest.raises(RuntimeError, match=f"JWT_EXPIRE_MINUTES deve ser no máximo {JWT_EXPIRE_MINUTES_MAXIMO}"):
        validar_configuracao()
    with pytest.raises(RuntimeError, match="JWT_EXPIRE_MINUTES"):
        with TestClient(criar_app()):
            pass


@pytest.mark.parametrize("valor", ["1", "15", "60"])
def test_expiracao_dentro_do_teto_e_aceita(monkeypatch, valor):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", valor)
    validar_configuracao()
    _, expira_em = create_access_token(1, "Gerente")
    assert expira_em == int(valor) * 60


def test_teto_da_expiracao_e_60_minutos():
    assert (JWT_EXPIRE_MINUTES_PADRAO, JWT_EXPIRE_MINUTES_MAXIMO) == (15, 60)


@pytest.mark.essenciais
def test_token_tem_expiracao_e_algoritmo_fixo():
    token, expira_em = create_access_token(1, "Gerente")
    assert jwt.get_unverified_header(token)["alg"] == JWT_ALGORITHM == "HS256"
    payload = decode_access_token(token)
    assert payload["exp"] - payload["iat"] == expira_em == 15 * 60


# ---------------------------------------------------------------------------
# CORS: origens por variável, nunca '*', sem credenciais
# ---------------------------------------------------------------------------
def _preflight(cliente, origem):
    return cliente.options(
        "/perfis",
        headers={"Origin": origem, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "Authorization"},
    )


def test_sem_cors_por_padrao(monkeypatch):
    monkeypatch.delenv("CORS_ORIGENS", raising=False)
    r = _preflight(TestClient(criar_app()), "http://localhost:5173")
    assert "access-control-allow-origin" not in r.headers


def test_cors_so_para_origens_configuradas(monkeypatch):
    monkeypatch.setenv("CORS_ORIGENS", "http://localhost:5173, https://thaf.exemplo.com.br/")
    cliente = TestClient(criar_app())
    for origem in ("http://localhost:5173", "https://thaf.exemplo.com.br"):
        r = _preflight(cliente, origem)
        assert r.headers["access-control-allow-origin"] == origem
        assert "access-control-allow-credentials" not in r.headers
    r = _preflight(cliente, "https://site-malicioso.example")
    assert "access-control-allow-origin" not in r.headers


@pytest.mark.parametrize("valor", ["*", "http://ok.local,*", "localhost:5173", "ftp://x"])
def test_cors_invalido_impede_a_subida(monkeypatch, valor):
    monkeypatch.setenv("CORS_ORIGENS", valor)
    with pytest.raises(RuntimeError, match="CORS_ORIGENS"):
        criar_app()


# ---------------------------------------------------------------------------
# Documentação: exposição configurável
# ---------------------------------------------------------------------------
def test_documentacao_habilitada_por_padrao(monkeypatch):
    monkeypatch.delenv("API_DOCS_HABILITADA", raising=False)
    cliente = TestClient(criar_app())
    for caminho in ("/docs", "/redoc", "/openapi.json"):
        assert cliente.get(caminho).status_code == 200


def test_documentacao_pode_ser_desligada(monkeypatch):
    monkeypatch.setenv("API_DOCS_HABILITADA", "false")
    cliente = TestClient(criar_app())
    for caminho in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert cliente.get(caminho).status_code == 404
    assert cliente.get("/health").status_code == 200


def test_documentacao_valor_invalido(monkeypatch):
    monkeypatch.setenv("API_DOCS_HABILITADA", "talvez")
    with pytest.raises(RuntimeError, match="API_DOCS_HABILITADA"):
        criar_app()


def test_env_example_documenta_variaveis_sem_valores_secretos():
    texto = pathlib.Path(".env.example").read_text(encoding="utf-8")
    for variavel in ("JWT_SECRET_KEY=", "CORS_ORIGENS=", "API_DOCS_HABILITADA=", "LOGIN_MAX_FALHAS="):
        assert variavel in texto
    for linha in texto.splitlines():
        if linha.startswith(("DATABASE_URL=", "JWT_SECRET_KEY=", "DB_SSL_CA=")):
            assert linha.split("=", 1)[1] == "", linha


# ---------------------------------------------------------------------------
# SQL só via ORM / parâmetros
# ---------------------------------------------------------------------------
def test_sem_sql_montado_como_texto_no_app():
    """Nenhum text()/exec_driver_sql nem SQL em string no código da API: toda consulta é
    construída pelo SQLAlchemy com parâmetros ligados."""
    padroes = re.compile(r"\btext\(|exec_driver_sql|[\"'f]\s*(SELECT|INSERT|UPDATE|DELETE)\s", re.IGNORECASE)
    achados = []
    for arquivo in pathlib.Path("app").rglob("*.py"):
        for n, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1):
            if padroes.search(linha) and not linha.lstrip().startswith("#"):
                achados.append(f"{arquivo}:{n}: {linha.strip()}")
    assert achados == []
