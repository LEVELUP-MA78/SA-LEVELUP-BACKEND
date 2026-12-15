"""Mascaramento e não exposição de segredos (T04-S3-A, passo 4)."""

import logging
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

import app.config as config
from app.database import get_db
from app.main import ERRO_INTERNO, app
from app.mascaramento import chaves_sensiveis, mascarar_email, mascarar_login, mascarar_matricula
from tests.apoio import (
    METODOS_ESCRITA,
    OS_VALIDA,
    cenario,  # noqa: F401 (fixture)
    corpo_valido,
    rotas_api,
)
from tests.conftest import login


# ---------------------------------------------------------------------------
# Função única de mascaramento
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("entrada", "saida"),
    [
        ("gerente@teste.local", "g***@teste.local"),
        ("a@b.com", "a***@b.com"),
        ("  Joao.Silva@empresa.com.br ", "J***@empresa.com.br"),
        ("sem-arroba", "***"),
        ("@dominio.com", "***"),
        ("usuario@", "***"),
        ("", "***"),
        (None, "***"),
    ],
)
def test_mascarar_email(entrada, saida):
    assert mascarar_email(entrada) == saida


@pytest.mark.parametrize(
    ("entrada", "saida"),
    [("G001", "G***1"), ("20231234", "2***4"), ("ABC", "A***C"), ("AB", "***"), ("", "***"), (None, "***")],
)
def test_mascarar_matricula(entrada, saida):
    assert mascarar_matricula(entrada) == saida


@pytest.mark.essenciais
def test_mascarar_login_escolhe_pelo_formato():
    assert mascarar_login("gerente@teste.local") == "g***@teste.local"
    assert mascarar_login(" G001 ") == "G***1"


def test_mascara_nao_deixa_o_valor_original():
    for valor in ("gerente@teste.local", "G001", "20231234"):
        assert valor not in mascarar_login(valor)


def test_chaves_sensiveis_recursivo():
    dados = {"a": 1, "user": {"senha_hash": "x", "itens": [{"password": 1}, {"ok": 2}]}, "access_token": "t"}
    assert chaves_sensiveis(dados) == ["$.user.senha_hash", "$.user.itens[0].password", "$.access_token"]
    assert chaves_sensiveis(dados, frozenset({"$.access_token"})) == ["$.user.senha_hash", "$.user.itens[0].password"]


# ---------------------------------------------------------------------------
# Nenhuma resposta da API contém senha, hash ou segredo
# ---------------------------------------------------------------------------
@pytest.fixture
def objetos(client, auth, cenario):  # noqa: F811
    """Um objeto de cada recurso, criado pela própria API (fluxo principal)."""
    ids = dict(cenario)
    r = client.post("/solicitacoes-servico", json={"reservatorio_id": ids["tq1"], "descricao_problema": "x"}, headers=auth("S001"))
    ids["id_ss"] = r.json()["id"]
    client.post(f"/solicitacoes-servico/{ids['id_ss']}/atribuir", json={"tecnico_responsavel_id": ids["T001"]}, headers=auth("C001"))
    client.post(f"/solicitacoes-servico/{ids['id_ss']}/iniciar", headers=auth("T001"))
    ids["id_os"] = client.post(f"/solicitacoes-servico/{ids['id_ss']}/ordens-servico", json=OS_VALIDA, headers=auth("T001")).json()["id"]
    ids["id_pmp"] = client.post("/preventivas", json=corpo_valido(("POST", "/preventivas"), ids), headers=auth("G001")).json()["id"]
    ids.update(id_usuario=ids["T001"], id_setor=ids["setor"], id_reservatorio=ids["tq1"])
    return ids


LEITURAS = sorted(c for (m, c) in rotas_api() if m == "GET")
PARAMS = {"/preventivas/calendario": {"inicio": "2026-12-01", "fim": "2027-06-30"}}
PERMITIDAS_LOGIN = frozenset({"$.access_token", "$.token_type"})


def _sem_segredos(r, permitidas=frozenset()):
    assert r.status_code < 400, r.text
    assert chaves_sensiveis(r.json(), permitidas) == [], r.request.url
    assert "$2b$" not in r.text and "senha" not in r.text.lower()


@pytest.mark.parametrize("caminho", LEITURAS)
@pytest.mark.essenciais
def test_toda_leitura_sem_segredos(client, auth, objetos, caminho):
    url = re.sub(r"\{([^}]+)\}", lambda m: str(objetos[m.group(1)]), caminho)
    _sem_segredos(client.get(url, params=PARAMS.get(caminho), headers=auth("G001")))


def test_escritas_e_login_sem_segredos(client, auth, objetos):
    _sem_segredos(login(client, "gerente@teste.local"), PERMITIDAS_LOGIN)
    usuario = client.post("/usuarios", json=corpo_valido(("POST", "/usuarios"), objetos), headers=auth("G001"))
    _sem_segredos(usuario)
    _sem_segredos(client.patch(f"/usuarios/{usuario.json()['id']}", json={"senha": "outra-senha-123"}, headers=auth("G001")))
    _sem_segredos(client.post(f"/solicitacoes-servico/{objetos['id_ss']}/validar", json={"aprovado": True}, headers=auth("S001")))
    _sem_segredos(client.post(f"/preventivas/{objetos['id_pmp']}/concluir", headers=auth("C001")))


def test_erros_sem_segredos(client, auth):
    for r in (
        client.get("/usuarios/1"),
        client.post("/auth/login", json={"login": "G001", "password": "errada-123"}),
    ):
        assert r.status_code in (401, 403)
        assert chaves_sensiveis(r.json()) == []
        assert "errada-123" not in r.text


@pytest.mark.parametrize(
    ("caminho", "corpo", "segredo"),
    [
        ("/usuarios", {"perfil_id": 1, "matricula": "Z1", "nome_usuario": "Zzz", "cargo": "c", "email_usuario": "z@z.com", "senha": "curta1"}, "curta1"),
        ("/usuarios", {"perfil_id": 1, "matricula": "Z1", "nome_usuario": "Zzz", "cargo": "c", "email_usuario": "z@z.com", "senha": "ç" * 40}, "ç" * 40),
        ("/auth/login", {"login": "G001", "password": "S3gredo!" * 10}, "S3gredo!"),
        ("/auth/login", {"login": "G001", "password": "abc12"}, "abc12"),
    ],
)
@pytest.mark.essenciais
def test_422_nao_ecoa_o_valor_enviado(client, auth, caminho, corpo, segredo):
    """O 422 padrão do FastAPI devolve o campo 'input' com o valor recusado: uma senha
    curta/longa voltava na resposta. O handler de validação remove o 'input'."""
    r = client.post(caminho, json=corpo, headers=auth("G001"))
    assert r.status_code == 422
    assert segredo not in r.text
    assert all("input" not in erro for erro in r.json()["detail"])
    assert all({"loc", "msg", "type"} <= set(erro) for erro in r.json()["detail"])


# ---------------------------------------------------------------------------
# OpenAPI: nenhum modelo de RESPOSTA tem campo sensível
# ---------------------------------------------------------------------------
def _refs(no) -> set[str]:
    achados = set()
    if isinstance(no, dict):
        if "$ref" in no:
            achados.add(no["$ref"].rsplit("/", 1)[-1])
        for v in no.values():
            achados |= _refs(v)
    elif isinstance(no, list):
        for v in no:
            achados |= _refs(v)
    return achados


def test_openapi_modelos_de_resposta_sem_campos_sensiveis():
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    de_resposta = set()
    for operacoes in spec["paths"].values():
        for op in operacoes.values():
            de_resposta |= _refs(op.get("responses", {}))
    # Fecha o conjunto: modelos usados dentro dos modelos de resposta.
    pendentes = list(de_resposta)
    while pendentes:
        for ref in _refs(schemas[pendentes.pop()]) - de_resposta:
            de_resposta.add(ref)
            pendentes.append(ref)
    assert de_resposta, "nenhum schema de resposta encontrado"
    for nome in de_resposta:
        props = schemas[nome].get("properties", {})
        permitidas = {"access_token", "token_type"} if nome == "TokenResponse" else set()
        assert chaves_sensiveis(props, frozenset(f"$.{p}" for p in permitidas)) == [], nome


def test_openapi_campos_de_senha_sao_so_de_entrada():
    schemas = app.openapi()["components"]["schemas"]
    for modelo, campo in (("LoginRequest", "password"), ("UsuarioCreate", "senha"), ("UsuarioUpdate", "senha")):
        prop = schemas[modelo]["properties"][campo]
        assert prop.get("writeOnly") is True and prop.get("format") == "password", (modelo, prop)


# ---------------------------------------------------------------------------
# Erro 500: mensagem genérica; detalhe só no log interno
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_500_generico_sem_stack_sql_nem_caminho(session_factory, auth, monkeypatch, caplog):
    segredo = "SELECT senha_hash FROM usuarios WHERE email_usuario='x' -- C:\\app\\routers\\setores.py"

    def _quebra(*_a, **_k):
        raise RuntimeError(segredo)

    monkeypatch.setattr("app.routers.setores._nome_em_uso", _quebra)

    def _db():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    try:
        with caplog.at_level(logging.ERROR, logger="thaf.erros"):
            r = TestClient(app, raise_server_exceptions=False).post("/setores", json={"nome_setor": "X"}, headers=auth("G001"))
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 500
    assert r.json() == {"detail": ERRO_INTERNO}
    for vazamento in ("Traceback", "SELECT", "senha_hash", ".py", "RuntimeError", "C:\\"):
        assert vazamento not in r.text
    interno = [x for x in caplog.records if x.name == "thaf.erros"]
    assert interno and interno[0].exc_info and segredo in str(interno[0].exc_info[1])


# ---------------------------------------------------------------------------
# Configuração: segredos nunca aparecem em repr/str nem em mensagens de erro
# ---------------------------------------------------------------------------
URL_FALSA = "mysql+pymysql://usuario_falso:SenhaFalsa123@host.invalid:3306/banco?charset=utf8mb4"


def test_modulo_de_config_nao_guarda_segredos(monkeypatch):
    """Não existe objeto Settings: config.py lê o ambiente sob demanda e não guarda o valor
    em atributo de módulo; nada no repr do módulo/atributos pode conter o segredo."""
    monkeypatch.setenv("DATABASE_URL", URL_FALSA)
    segredo_jwt = "chave-jwt-falsa-com-mais-de-32-caracteres-123"
    monkeypatch.setenv("JWT_SECRET_KEY", segredo_jwt)
    assert config.get_database_url() == URL_FALSA  # lido na hora
    texto = repr(config) + str(config) + " ".join(repr(v) for v in vars(config).values())
    assert "SenhaFalsa123" not in texto and segredo_jwt not in texto


def test_mensagens_de_erro_de_config_nao_ecoam_valores(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_SSL_CA", str(tmp_path / "SEGREDO-caminho-inexistente.pem"))
    with pytest.raises(RuntimeError) as erro:
        config.get_db_ssl_ca()
    assert "SEGREDO" not in str(erro.value)
    monkeypatch.setenv("LOGIN_MAX_FALHAS", "SEGREDO")
    with pytest.raises(RuntimeError) as erro:
        config.get_login_max_falhas()
    assert "SEGREDO" not in str(erro.value)


def test_repr_do_engine_mascara_a_senha_e_esconde_parametros(monkeypatch):
    from app import database

    monkeypatch.setattr(database, "get_database_url", lambda: URL_FALSA)
    monkeypatch.setattr(database, "get_db_ssl_ca", lambda: "ca-ficticio.pem")
    engine = database.create_db_engine()  # não conecta: só monta o engine
    try:
        assert "SenhaFalsa123" not in repr(engine) and "SenhaFalsa123" not in str(engine.url)
        assert "***" in repr(engine)
        assert engine.hide_parameters is True  # valores dos parâmetros fora das mensagens de erro
    finally:
        engine.dispose()
    assert "SenhaFalsa123" not in repr(create_engine(URL_FALSA))


def test_escritas_sem_corpo_de_resposta_com_segredo_no_inventario():
    """Sanidade do inventário usado acima: há escritas e leituras para varrer."""
    assert LEITURAS and any(m in METODOS_ESCRITA for m, _ in rotas_api())
