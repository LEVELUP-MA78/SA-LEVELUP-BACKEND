"""Congelamento da API (T04-S3-B): a versão é a mesma no código, na OpenAPI gerada, no
/health e nos documentos; o documento de congelamento lista todas as rotas do contrato e o
de lacunas lista todas as lacunas herdadas da S3-A. Dados SIMULADOS (SQLite em memória)."""

import json
import pathlib
import re

import pytest

from app import API_VERSION, __version__
from app.main import app

pytestmark = pytest.mark.essenciais

DOCS = pathlib.Path("docs")
ESPEC = app.openapi()


def test_versao_congelada():
    assert API_VERSION == __version__ == "1.0.0-rc1"
    assert app.version == ESPEC["info"]["version"] == API_VERSION
    arquivo = json.loads((DOCS / "openapi.json").read_text(encoding="utf-8"))
    assert arquivo["info"]["version"] == API_VERSION


def test_health_devolve_a_versao(client):
    assert client.get("/health").json() == {"status": "ok", "version": API_VERSION}


def test_descricao_da_api_cita_a_versao_congelada():
    assert API_VERSION in app.description


def test_documento_de_congelamento_lista_todas_as_rotas():
    """Rota nova (ou removida) sem atualizar docs/CONGELAMENTO-API.md quebra o teste."""
    texto = (DOCS / "CONGELAMENTO-API.md").read_text(encoding="utf-8")
    assert API_VERSION in texto
    no_contrato = {f"{m.upper()} {p}" for p, ops in ESPEC["paths"].items() for m in ops}
    no_documento = set(re.findall(r"`((?:GET|POST|PATCH|PUT|DELETE) /[^`]*)`", texto))
    assert no_contrato - no_documento == set(), "rotas do contrato fora do documento"
    assert no_documento - no_contrato == set(), "documento cita rota que não existe no contrato"


@pytest.mark.parametrize("arquivo", ["LACUNAS-T04.md", "CONGELAMENTO-API.md", "HANDOFF-FRONTEND.md", "CHECKLIST-REVISAO-PRS.md", "PERGUNTAS-PARA-O-GRUPO.md", "TESTES.md"])
def test_documentos_avisam_que_os_dados_sao_simulados(arquivo):
    assert "SIMULADOS" in (DOCS / arquivo).read_text(encoding="utf-8")


def test_lista_de_lacunas_tem_todas_as_herdadas_da_s3a():
    texto = (DOCS / "LACUNAS-T04.md").read_text(encoding="utf-8")
    ids = [f"a{i}" for i in range(1, 7)] + [f"b{i}" for i in range(1, 20)]
    faltando = [i for i in ids if not re.search(rf"^\| {i} \|", texto, re.M)]
    assert faltando == []
