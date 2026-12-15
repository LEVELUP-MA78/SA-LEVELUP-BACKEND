import pytest

from app.security import decode_access_token
from tests.conftest import login


@pytest.mark.parametrize("identificador", ["gerente@teste.local", "GERENTE@teste.local", "G001"])
@pytest.mark.essenciais
def test_login_ok_por_email_ou_matricula(client, identificador):
    r = login(client, identificador)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["user"]["email"] == "gerente@teste.local"
    assert body["user"]["registration"] == "G001"
    assert body["user"]["profile_name"] == "Gerente"
    assert "senha_hash" not in body["user"]
    payload = decode_access_token(body["access_token"])
    assert payload["perfil"] == "Gerente"
    assert payload["exp"] - payload["iat"] == 15 * 60


@pytest.mark.essenciais
def test_login_senha_errada_401(client):
    assert login(client, "gerente@teste.local", "senha-errada-999").status_code == 401


@pytest.mark.essenciais
def test_login_inexistente_401_mesma_resposta(client):
    senha_errada = login(client, "gerente@teste.local", "senha-errada-999")
    email_inexistente = login(client, "ninguem@teste.local")
    matricula_inexistente = login(client, "X999")
    assert email_inexistente.status_code == 401
    assert matricula_inexistente.status_code == 401
    # Mesmo corpo em todos os casos: não revela se o e-mail/matrícula existe.
    assert email_inexistente.json() == senha_errada.json() == matricula_inexistente.json()


@pytest.mark.parametrize("identificador", ["inativo@teste.local", "ativo-nulo@teste.local"])
@pytest.mark.essenciais
def test_login_usuario_inativo_ou_ativo_nulo_401(client, identificador):
    assert login(client, identificador).status_code == 401
