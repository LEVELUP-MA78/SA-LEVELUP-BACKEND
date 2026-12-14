"""OpenAPI vigente (T04-S3-A, passo 6): docs/openapi.json igual ao app.openapi() atual e cada
operação documentada (tags, resumo, descrição em português, Bearer e respostas de erro)."""

import json
import pathlib

import pytest

from app.main import app
from tests.apoio import MATRIZ, REGRA_POR_OBJETO, ROTAS_PUBLICAS, TODOS

ARQUIVO = pathlib.Path("docs/openapi.json")
ESPEC = json.loads(json.dumps(app.openapi()))  # normaliza tuplas etc. como no arquivo
OPERACOES = sorted((m.upper(), p) for p, ops in ESPEC["paths"].items() for m in ops)

# Escritas que podem responder 409 (valor único ou transição de estado).
COM_CONFLITO = {
    ("POST", "/usuarios"),
    ("PATCH", "/usuarios/{id_usuario}"),
    ("POST", "/setores"),
    ("PATCH", "/setores/{id_setor}"),
    ("POST", "/reservatorios"),
    ("PATCH", "/reservatorios/{id_reservatorio}"),
    ("PATCH", "/solicitacoes-servico/{id_ss}"),
    ("POST", "/solicitacoes-servico/{id_ss}/atribuir"),
    ("POST", "/solicitacoes-servico/{id_ss}/iniciar"),
    ("POST", "/solicitacoes-servico/{id_ss}/ordens-servico"),
    ("POST", "/solicitacoes-servico/{id_ss}/validar"),
    ("POST", "/preventivas"),
    ("PATCH", "/preventivas/{id_pmp}"),
    ("POST", "/preventivas/{id_pmp}/concluir"),
}


def _op(metodo, caminho) -> dict:
    return ESPEC["paths"][caminho][metodo.lower()]


@pytest.mark.essenciais
def test_arquivo_sem_deriva():
    """Falhou? Rode: python scripts/exportar_openapi.py (e revise o diff antes do commit)."""
    assert ARQUIVO.exists(), "docs/openapi.json não existe"
    assert json.loads(ARQUIVO.read_text(encoding="utf-8")) == ESPEC


@pytest.mark.essenciais
def test_toda_rota_da_api_esta_na_especificacao():
    assert set(OPERACOES) == set(MATRIZ) | set(ROTAS_PUBLICAS)


def test_esquema_bearer():
    assert ESPEC["components"]["securitySchemes"] == {
        "bearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "JWT devolvido por POST /auth/login, no cabeçalho Authorization: Bearer <token>.",
        }
    }


@pytest.mark.parametrize(("metodo", "caminho"), OPERACOES)
def test_operacao_documentada(metodo, caminho):
    op = _op(metodo, caminho)
    endpoint_auto = op["operationId"].split("_")[0]
    assert op.get("tags"), "sem tags"
    assert op.get("summary") and op["summary"].lower() != endpoint_auto.replace("_", " "), "sem resumo próprio"
    assert len(op.get("description", "")) >= 15, "sem descrição"

    rota = (metodo, caminho)
    codigos = set(op["responses"])
    if rota in ROTAS_PUBLICAS:
        assert "security" not in op
    else:
        assert op["security"] == [{"bearerAuth": []}]
        assert "401" in codigos
    if rota in MATRIZ and (MATRIZ[rota] != TODOS or rota in REGRA_POR_OBJETO):
        assert "403" in codigos
    if "{" in caminho:
        assert "404" in codigos
    if "requestBody" in op:
        assert {"413", "422"} <= codigos
    if rota in COM_CONFLITO:
        assert "409" in codigos
    for codigo in codigos - {"200", "201"}:
        assert op["responses"][codigo]["description"], codigo


def test_login_documenta_401_422_e_429_com_retry_after():
    respostas = _op("POST", "/auth/login")["responses"]
    assert {"401", "422", "429"} <= set(respostas)
    assert "Retry-After" in respostas["429"]["headers"]


def test_contrato_inicial_avisa_que_nao_e_o_vigente():
    inicio = pathlib.Path("docs/openapi-inicial.yaml").read_text(encoding="utf-8")[:600]
    assert "CONTRATO INICIAL" in inicio and "docs/openapi.json" in inicio
