"""Usuários (RF06-RF09) e técnicos. SQLite em memória (ver conftest).
Seeds: G001 Gerente, T001 Técnico, I001 Gerente inativo, N001 Gerente com ativo NULL,
C001 Coordenador, S001 Supervisor."""

import json
import logging

import pytest

from app.models import PerfilNome
from tests.conftest import login

SENHA_NOVA = "senha-nova-1234"  # fictícia


def _perfil_id(client, auth, nome: PerfilNome) -> int:
    itens = client.get("/usuarios", params={"page_size": 100}, headers=auth("G001")).json()["items"]
    return next(u["perfil_id"] for u in itens if u["perfil_nome"] == nome.value)


def _novo_usuario(perfil_id: int, **extra) -> dict:
    corpo = {
        "perfil_id": perfil_id,
        "matricula": "T900",
        "nome_usuario": "Técnico Novo",
        "cargo": "Técnico de manutenção",
        "turno": "2º Turno",
        "email_usuario": "Tecnico.Novo@Teste.local",
        "senha": SENHA_NOVA,
    }
    corpo.update(extra)
    return corpo


def _sem_segredo(resposta) -> None:
    texto = resposta.text
    assert "senha" not in texto
    assert "$2b$" not in texto  # prefixo de hash bcrypt


def _id_de(client, auth, matricula: str) -> int:
    itens = client.get("/usuarios", params={"page_size": 100}, headers=auth("G001")).json()["items"]
    return next(u["id"] for u in itens if u["matricula"] == matricula)


@pytest.fixture
def audit_log(caplog):
    """Captura o logger de auditoria (ele não propaga para o root)."""
    logger = logging.getLogger("thaf.auditoria")
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


def _eventos(caplog) -> list[dict]:
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "thaf.auditoria"]


# ---------------------------------------------------------------------------
# 401 sem token e 403 com perfil errado, em todas as rotas de usuários/técnicos
# ---------------------------------------------------------------------------
ROTAS = [
    # (método, caminho, corpo, matrícula com perfil SEM permissão)
    ("POST", "/usuarios", _novo_usuario(1), "C001"),
    ("GET", "/usuarios", None, "C001"),
    ("GET", "/usuarios/1", None, "S001"),
    ("PATCH", "/usuarios/2", {"cargo": "Outro"}, "T001"),
    ("GET", "/tecnicos", None, "T001"),
]


@pytest.mark.parametrize(("metodo", "caminho", "corpo", "_"), ROTAS)
def test_sem_token_401(client, metodo, caminho, corpo, _):
    r = client.request(metodo, caminho, json=corpo)
    assert r.status_code == 401


@pytest.mark.parametrize(("metodo", "caminho", "corpo", "matricula"), ROTAS)
def test_perfil_errado_403(client, auth, metodo, caminho, corpo, matricula):
    r = client.request(metodo, caminho, json=corpo, headers=auth(matricula))
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# POST /usuarios (RF06)
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_criar_usuario_201_sem_senha_e_com_login(client, auth):
    tecnico = _perfil_id(client, auth, PerfilNome.TECNICO)
    r = client.post("/usuarios", json=_novo_usuario(tecnico), headers=auth("G001"))
    assert r.status_code == 201
    body = r.json()
    _sem_segredo(r)
    assert body["email_usuario"] == "tecnico.novo@teste.local"  # gravado em minúsculas
    assert body["perfil_nome"] == "Técnico"
    assert body["ativo"] is True
    assert body["turno"] == "2º Turno"
    assert body["criado_em"] is not None
    # A senha foi gravada com bcrypt: o novo usuário consegue logar.
    assert login(client, "tecnico.novo@teste.local", SENHA_NOVA).status_code == 200


def test_criar_usuario_turno_padrao_administrativo(client, auth):
    corpo = _novo_usuario(1)
    del corpo["turno"]
    r = client.post("/usuarios", json=corpo, headers=auth("G001"))
    assert r.status_code == 201
    assert r.json()["turno"] == "Administrativo"


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("matricula", "G001"), ("email_usuario", "GERENTE@teste.local")],
)
@pytest.mark.essenciais
def test_criar_usuario_duplicado_409(client, auth, campo, valor):
    r = client.post("/usuarios", json=_novo_usuario(1, **{campo: valor}), headers=auth("G001"))
    assert r.status_code == 409


def test_criar_usuario_perfil_inexistente_404(client, auth):
    r = client.post("/usuarios", json=_novo_usuario(999), headers=auth("G001"))
    assert r.status_code == 404
    assert r.json() == {"detail": "Perfil não encontrado."}


@pytest.mark.parametrize(
    "alteracao",
    [
        {"senha": "curta12"},  # 7 caracteres (mínimo 8)
        {"senha": "a" * 73},  # acima do limite de 72 bytes do bcrypt
        {"email_usuario": "sem-arroba"},
        {"turno": "Noturno"},
        {"perfil_id": 0},
        {"nome_usuario": "  "},
        {"senha_hash": "$2b$12$tentativa-de-gravar-hash-direto"},  # campo extra proibido
    ],
)
def test_criar_usuario_invalido_422(client, auth, alteracao):
    r = client.post("/usuarios", json={**_novo_usuario(1), **alteracao}, headers=auth("G001"))
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# GET /usuarios (RF08): paginação e filtros
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_listar_usuarios_paginado(client, auth):
    r = client.get("/usuarios", params={"page": 1, "page_size": 2}, headers=auth("G001"))
    assert r.status_code == 200
    body = r.json()
    assert (body["page"], body["page_size"], body["total"]) == (1, 2, 6)
    assert [u["matricula"] for u in body["items"]] == ["G001", "T001"]
    _sem_segredo(r)

    pagina3 = client.get("/usuarios", params={"page": 3, "page_size": 2}, headers=auth("G001")).json()
    assert [u["matricula"] for u in pagina3["items"]] == ["C001", "S001"]
    alem = client.get("/usuarios", params={"page": 9, "page_size": 2}, headers=auth("G001")).json()
    assert alem["items"] == [] and alem["total"] == 6


# ---------------------------------------------------------------------------
# Busca textual q (T04-S3-B, lacuna a5; prevista no contrato inicial: nome, e-mail ou matrícula)
# ---------------------------------------------------------------------------
def _matriculas(client, auth, **params) -> tuple[int, list[str]]:
    r = client.get("/usuarios", params=params, headers=auth("G001"))
    assert r.status_code == 200, r.text
    _sem_segredo(r)
    return r.json()["total"], [u["matricula"] for u in r.json()["items"]]


@pytest.mark.parametrize(
    ("q", "esperadas"),
    [
        ("gerente", ["G001"]),  # e-mail
        ("GERENTE@TESTE", ["G001"]),  # sem diferenciar maiúsculas
        ("usuário t00", ["T001"]),  # nome
        ("C001", ["C001"]),  # matrícula (e nome "Usuário C001")
        ("i00", ["I001"]),  # parte da matrícula, sem diferenciar maiúsculas
        ("teste.local", ["G001", "T001", "I001", "N001", "C001", "S001"]),
        ("nao-existe-ninguem", []),
    ],
)
@pytest.mark.essenciais
def test_busca_q_por_nome_email_ou_matricula(client, auth, q, esperadas):
    assert _matriculas(client, auth, q=q, page_size=100) == (len(esperadas), esperadas)


def test_busca_q_combina_com_filtros_e_paginacao(client, auth):
    assert _matriculas(client, auth, q="teste.local", ativo="true", page_size=2) == (4, ["G001", "T001"])
    assert _matriculas(client, auth, q="teste.local", ativo="false", page_size=100) == (2, ["I001", "N001"])


@pytest.mark.parametrize("q", ["%", "_", "%%", "%e%", "____"])
def test_busca_q_curingas_sao_literais(client, auth, q):
    """% e _ não viram curinga do LIKE: sem usuário com esses caracteres, nada volta."""
    assert _matriculas(client, auth, q=q) == (0, [])


def test_busca_q_acha_curinga_literal(client, auth):
    perfil = _perfil_id(client, auth, PerfilNome.TECNICO)
    corpo = _novo_usuario(perfil, nome_usuario="Ana 100%_Silva", email_usuario="ana@teste.local")
    assert client.post("/usuarios", json=corpo, headers=auth("G001")).status_code == 201
    assert _matriculas(client, auth, q="100%_") == (1, ["T900"])
    assert _matriculas(client, auth, q="%") == (1, ["T900"])
    assert _matriculas(client, auth, q="100x") == (0, [])


@pytest.mark.parametrize("q", ["", "x" * 101])
def test_busca_q_tamanho_invalido_422(client, auth, q):
    assert client.get("/usuarios", params={"q": q}, headers=auth("G001")).status_code == 422


def test_busca_q_so_gerente(client, auth):
    assert client.get("/usuarios", params={"q": "a"}, headers=auth("C001")).status_code == 403
    assert client.get("/usuarios", params={"q": "a"}).status_code == 401


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"ativo": "talvez"}])
def test_listar_usuarios_parametros_invalidos_422(client, auth, params):
    assert client.get("/usuarios", params=params, headers=auth("G001")).status_code == 422


@pytest.mark.parametrize(
    ("params", "esperadas"),
    [
        ({"ativo": "true"}, {"G001", "T001", "C001", "S001"}),
        # ativo NULL no banco conta como inativo (mesma regra do login).
        ({"ativo": "false"}, {"I001", "N001"}),
    ],
)
def test_listar_usuarios_filtro_ativo(client, auth, params, esperadas):
    body = client.get("/usuarios", params=params, headers=auth("G001")).json()
    assert {u["matricula"] for u in body["items"]} == esperadas
    assert body["total"] == len(esperadas)


def test_listar_usuarios_filtro_perfil_e_ativo(client, auth):
    gerente = _perfil_id(client, auth, PerfilNome.GERENTE)
    body = client.get(
        "/usuarios", params={"perfil_id": gerente, "ativo": "false"}, headers=auth("G001")
    ).json()
    assert {u["matricula"] for u in body["items"]} == {"I001", "N001"}
    assert all(u["ativo"] is False for u in body["items"])


# ---------------------------------------------------------------------------
# GET /usuarios/{id}
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_obter_usuario_200(client, auth):
    r = client.get("/usuarios/1", headers=auth("G001"))
    assert r.status_code == 200
    assert r.json()["matricula"] == "G001"
    _sem_segredo(r)


def test_obter_usuario_inexistente_404(client, auth):
    assert client.get("/usuarios/999", headers=auth("G001")).status_code == 404


# ---------------------------------------------------------------------------
# PATCH /usuarios/{id} (RF07, RF09)
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_atualizar_dados_e_perfil(client, auth):
    tecnico = _id_de(client, auth, "T001")
    coordenador = _perfil_id(client, auth, PerfilNome.COORDENADOR)
    r = client.patch(
        f"/usuarios/{tecnico}",
        json={
            "nome_usuario": "Nome Atualizado",
            "cargo": "Coordenador de turno",
            "turno": "3º Turno",
            "email_usuario": "Novo.Email@teste.local",
            "perfil_id": coordenador,
        },
        headers=auth("G001"),
    )
    assert r.status_code == 200
    body = r.json()
    _sem_segredo(r)
    assert body["nome_usuario"] == "Nome Atualizado"
    assert body["turno"] == "3º Turno"
    assert body["email_usuario"] == "novo.email@teste.local"
    assert (body["perfil_id"], body["perfil_nome"]) == (coordenador, "Coordenador")


def test_redefinir_senha(client, auth):
    tecnico = _id_de(client, auth, "T001")
    r = client.patch(f"/usuarios/{tecnico}", json={"senha": SENHA_NOVA}, headers=auth("G001"))
    assert r.status_code == 200
    _sem_segredo(r)
    assert login(client, "T001", SENHA_NOVA).status_code == 200
    assert login(client, "T001").status_code == 401  # senha antiga deixou de valer


@pytest.mark.essenciais
def test_inativar_usuario_bloqueia_login_e_token(client, auth):
    tecnico = _id_de(client, auth, "T001")
    token_antigo = auth("T001")
    assert login(client, "T001").status_code == 200

    r = client.patch(f"/usuarios/{tecnico}", json={"ativo": False}, headers=auth("G001"))
    assert r.status_code == 200
    assert r.json()["ativo"] is False

    assert login(client, "T001").status_code == 401
    # Token emitido antes da inativação também deixa de valer.
    assert client.get("/setores", headers=token_antigo).status_code == 401
    # O usuário continua existindo (sem DELETE físico) e pode ser reativado.
    assert client.get(f"/usuarios/{tecnico}", headers=auth("G001")).status_code == 200
    assert client.patch(f"/usuarios/{tecnico}", json={"ativo": True}, headers=auth("G001")).status_code == 200
    assert login(client, "T001").status_code == 200


def test_gerente_nao_inativa_a_si_mesmo_409(client, auth):
    eu = _id_de(client, auth, "G001")
    r = client.patch(f"/usuarios/{eu}", json={"ativo": False}, headers=auth("G001"))
    assert r.status_code == 409
    assert r.json() == {"detail": "Um Gerente não pode inativar a si mesmo."}
    assert login(client, "G001").status_code == 200


def test_atualizar_email_duplicado_409(client, auth):
    tecnico = _id_de(client, auth, "T001")
    r = client.patch(f"/usuarios/{tecnico}", json={"email_usuario": "gerente@teste.local"}, headers=auth("G001"))
    assert r.status_code == 409


def test_atualizar_mesmo_email_do_proprio_usuario_200(client, auth):
    tecnico = _id_de(client, auth, "T001")
    r = client.patch(f"/usuarios/{tecnico}", json={"email_usuario": "tecnico@teste.local"}, headers=auth("G001"))
    assert r.status_code == 200


@pytest.mark.parametrize(
    "corpo",
    [
        {},  # nenhum campo
        {"nome_usuario": None},  # null em campo NOT NULL
        {"senha": "curta12"},
        {"matricula": "X1"},  # matrícula não é editável nesta versão
        {"senha_hash": "qualquer"},
    ],
)
def test_atualizar_usuario_invalido_422(client, auth, corpo):
    assert client.patch("/usuarios/2", json=corpo, headers=auth("G001")).status_code == 422


def test_atualizar_usuario_404(client, auth):
    assert client.patch("/usuarios/999", json={"cargo": "X"}, headers=auth("G001")).status_code == 404
    r = client.patch("/usuarios/2", json={"perfil_id": 999}, headers=auth("G001"))
    assert r.status_code == 404


def test_nao_existe_delete_de_usuario(client, auth):
    assert client.delete("/usuarios/2", headers=auth("G001")).status_code == 405


# ---------------------------------------------------------------------------
# Auditoria provisória (RN-003): log estruturado sem senha, hash nem token
# ---------------------------------------------------------------------------
def test_auditoria_registra_sem_segredos(client, auth, audit_log):
    cabecalho = auth("G001")
    token = cabecalho["Authorization"].removeprefix("Bearer ")
    criado = client.post("/usuarios", json=_novo_usuario(1), headers=cabecalho).json()
    client.patch(f"/usuarios/{criado['id']}", json={"senha": "outra-senha-999"}, headers=cabecalho)
    client.patch(f"/usuarios/{criado['id']}", json={"ativo": False}, headers=cabecalho)
    client.post("/usuarios", json=_novo_usuario(1), headers=cabecalho)  # duplicado -> 409

    eventos = _eventos(audit_log)
    gerente = _id_de(client, auth, "G001")
    resumo = [(e["acao"], e["resultado"], e["alvo_id"]) for e in eventos]
    assert resumo == [
        ("usuario.criar", "sucesso", criado["id"]),
        ("usuario.atualizar", "sucesso", criado["id"]),
        ("usuario.inativar", "sucesso", criado["id"]),
        ("usuario.criar", "conflito", None),
    ]
    for e in eventos:
        assert e["autor_id"] == gerente
        assert e["alvo"] == "usuario"
        assert e["ip"] == "testclient"
        assert e["timestamp"]
    assert eventos[1]["campos"] == ["senha"]  # só o NOME do campo

    texto = audit_log.text
    for segredo in (SENHA_NOVA, "outra-senha-999", "$2b$", token):
        assert segredo not in texto


# ---------------------------------------------------------------------------
# GET /tecnicos (PROPOSTA)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("matricula", ["G001", "C001", "S001"])
def test_listar_tecnicos_200(client, auth, matricula):
    r = client.get("/tecnicos", headers=auth(matricula))
    assert r.status_code == 200
    body = r.json()
    assert [u["matricula"] for u in body["items"]] == ["T001"]
    assert body["total"] == 1
    _sem_segredo(r)


def test_listar_tecnicos_ignora_inativos_e_pagina(client, auth):
    tecnico = _perfil_id(client, auth, PerfilNome.TECNICO)
    for i in range(3):
        corpo = _novo_usuario(tecnico, matricula=f"T90{i}", email_usuario=f"t90{i}@teste.local")
        assert client.post("/usuarios", json=corpo, headers=auth("G001")).status_code == 201
    client.patch(f"/usuarios/{_id_de(client, auth, 'T001')}", json={"ativo": False}, headers=auth("G001"))

    body = client.get("/tecnicos", params={"page_size": 2}, headers=auth("S001")).json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    todas = client.get("/tecnicos", params={"page_size": 100}, headers=auth("S001")).json()["items"]
    assert "T001" not in {u["matricula"] for u in todas}
