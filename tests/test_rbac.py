from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.config import JWT_ALGORITHM, get_jwt_secret_key
from tests.conftest import bearer, login

ROTA = "/exemplo/restrito"  # permitida para Gerente e Coordenador


@pytest.mark.essenciais
def test_rota_sem_token_401(client):
    r = client.get(ROTA)
    assert r.status_code == 401
    assert r.headers.get("www-authenticate") == "Bearer"


@pytest.mark.essenciais
def test_rota_token_invalido_401(client):
    assert client.get(ROTA, headers=bearer("token.invalido.xyz")).status_code == 401


@pytest.mark.essenciais
def test_rota_token_expirado_401(client):
    agora = datetime.now(timezone.utc)
    expirado = jwt.encode(
        {"sub": "1", "perfil": "Gerente", "iat": agora - timedelta(hours=1), "exp": agora - timedelta(minutes=1)},
        get_jwt_secret_key(),
        algorithm=JWT_ALGORITHM,
    )
    assert client.get(ROTA, headers=bearer(expirado)).status_code == 401


@pytest.mark.essenciais
def test_rota_perfil_errado_403(client):
    token = login(client, "tecnico@teste.local").json()["access_token"]
    r = client.get(ROTA, headers=bearer(token))
    assert r.status_code == 403
    assert r.json() == {"detail": "Perfil sem permissão para esta operação."}


@pytest.mark.essenciais
def test_rota_perfil_certo_200(client):
    token = login(client, "G001").json()["access_token"]
    r = client.get(ROTA, headers=bearer(token))
    assert r.status_code == 200
    assert r.json()["perfil"] == "Gerente"
