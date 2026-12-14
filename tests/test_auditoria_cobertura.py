"""Cobertura da auditoria (RN-003, T04-S3-A passo 3). Percorre TODAS as escritas de
app.routes e prova que cada uma gera registro com quem (id e perfil), ação, entidade, id da
entidade, timestamp UTC e resultado; e que o login (sucesso e falha) também registra.

O log é PROVISÓRIO (não é imutável): a tabela logs_auditoria é lacuna do schema."""

import itertools
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.auditoria import ENTIDADE_DESCONHECIDA, entidade_do_caminho
from app.main import ERRO_INTERNO, app
from app.models import PlanoManutencaoPreventiva, SolicitacaoServico
from tests.apoio import (
    MATRIZ,
    METODOS_ESCRITA,
    OS_VALIDA,
    PERFIS,
    audit_log,  # noqa: F401 (fixture)
    cenario,  # noqa: F401 (fixture)
    chamar,
    corpo_valido,
    eventos,
    preencher,
    rotas_api,
)
from tests.conftest import SENHA_TESTE, login

PERFIL_DA_MATRICULA = {m: p for p, m in PERFIS.items()}
CAMPOS_OBRIGATORIOS = {"timestamp", "autor_id", "autor_perfil", "acao", "alvo", "alvo_id", "ip", "resultado"}

ESCRITAS = sorted(r for r in rotas_api() if r[0] in METODOS_ESCRITA and r != ("POST", "/auth/login"))


def _ss(sf, ids, status) -> int:
    with sf() as s:
        ss = SolicitacaoServico(
            reservatorio_id=ids["tq1"],
            solicitante_id=ids["S001"],
            tecnico_responsavel_id=ids["T001"],
            descricao_problema="Vazamento",
            status=status,
        )
        s.add(ss)
        s.commit()
        return ss.id_ss


_SEQ = itertools.count(1)


def _pmp(sf, ids) -> int:
    with sf() as s:
        plano = PlanoManutencaoPreventiva(
            reservatorio_id=ids["tq1"],
            tecnico_responsavel_id=ids["T001"],
            codigo_pmp=f"PMP-{next(_SEQ)}",
            titulo_atividade="Limpeza",
            frequencia="Mensal",
            data_proxima_execucao=date(2026, 12, 20),
        )
        s.add(plano)
        s.commit()
        return plano.id_pmp


# Escrita -> (quem, id do caminho, ação, entidade esperadas). O id do caminho é montado
# com o cenário; a entidade criada vem do corpo da resposta.
def _caso(rota, sf, ids):
    _, caminho = rota
    casos = {
        "/usuarios": ("G001", None, "usuario.criar", "usuario"),
        "/usuarios/{id_usuario}": ("G001", ids["T002"], "usuario.atualizar", "usuario"),
        "/setores": ("G001", None, "setor.criar", "setor"),
        "/setores/{id_setor}": ("C001", ids["setor"], "setor.atualizar", "setor"),
        "/reservatorios": ("C001", None, "reservatorio.criar", "reservatorio"),
        "/reservatorios/{id_reservatorio}": ("G001", ids["tq1"], "reservatorio.atualizar", "reservatorio"),
        "/solicitacoes-servico": ("S001", None, "solicitacao.criar", "solicitacao_servico"),
        "/solicitacoes-servico/{id_ss}": ("G001", lambda: _ss(sf, ids, "Aberta"), "solicitacao.atualizar", "solicitacao_servico"),
        "/solicitacoes-servico/{id_ss}/atribuir": ("C001", lambda: _ss(sf, ids, "Aberta"), "solicitacao.atribuir", "solicitacao_servico"),
        "/solicitacoes-servico/{id_ss}/iniciar": ("T001", lambda: _ss(sf, ids, "Em Análise"), "solicitacao.iniciar", "solicitacao_servico"),
        "/solicitacoes-servico/{id_ss}/ordens-servico": ("T001", lambda: _ss(sf, ids, "Em Execução"), "ordem_servico.registrar", "ordem_servico"),
        "/solicitacoes-servico/{id_ss}/validar": ("S001", lambda: _ss(sf, ids, "Aguardando Validação"), "solicitacao.aprovar", "solicitacao_servico"),
        "/preventivas": ("G001", None, "preventiva.criar", "preventiva"),
        "/preventivas/{id_pmp}": ("C001", lambda: _pmp(sf, ids), "preventiva.atualizar", "preventiva"),
        "/preventivas/{id_pmp}/concluir": ("T001", lambda: _pmp(sf, ids), "preventiva.concluir", "preventiva"),
    }
    quem, id_caminho, acao, alvo = casos[caminho]
    if callable(id_caminho):
        id_caminho = id_caminho()
    return quem, id_caminho, acao, alvo


def _assert_evento_completo(e: dict) -> None:
    assert CAMPOS_OBRIGATORIOS <= set(e), e
    momento = datetime.fromisoformat(e["timestamp"])
    assert momento.utcoffset() == timedelta(0), "timestamp deve ser UTC"
    assert e["ip"] == "testclient"


@pytest.mark.essenciais
def test_toda_escrita_tem_caso_de_auditoria(session_factory, cenario):  # noqa: F811
    """Escrita nova sem caso aqui quebra o teste: decida a ação de auditoria dela."""
    for rota in ESCRITAS:
        _caso(rota, session_factory, cenario)


@pytest.mark.parametrize(("metodo", "caminho"), ESCRITAS)
@pytest.mark.essenciais
def test_escrita_com_sucesso_gera_registro_da_rota(client, auth, session_factory, cenario, audit_log, metodo, caminho):  # noqa: F811
    rota = (metodo, caminho)
    quem, id_caminho, acao, alvo = _caso(rota, session_factory, cenario)
    audit_log.clear()
    r = chamar(client, metodo, preencher(caminho, id_caminho), headers=auth(quem), corpo=corpo_valido(rota, cenario))
    assert r.status_code in (200, 201), r.text

    evts = eventos(audit_log)
    assert len(evts) == 1, evts
    e = evts[0]
    _assert_evento_completo(e)
    assert (e["acao"], e["alvo"], e["resultado"]) == (acao, alvo, "sucesso")
    assert e["autor_id"] == cenario[quem]
    assert e["autor_perfil"] == PERFIL_DA_MATRICULA[quem]
    assert e["alvo_id"] == r.json()["id"]


# Registro de reserva: entidade pelo 1º segmento do caminho (escrito à mão de propósito, para
# que mudar o mapa em app/auditoria.py quebre o teste). T04-S3-B, lacuna a3.
ENTIDADE_DO_RECURSO = {
    "usuarios": "usuario",
    "setores": "setor",
    "reservatorios": "reservatorio",
    "solicitacoes-servico": "solicitacao_servico",
    "preventivas": "preventiva",
}


@pytest.mark.parametrize(("metodo", "caminho"), ESCRITAS)
@pytest.mark.essenciais
def test_escrita_sem_token_gera_registro_de_rejeicao(client, audit_log, metodo, caminho):  # noqa: F811
    chamar(client, metodo, preencher(caminho, 1), corpo={})
    [e] = eventos(audit_log)
    _assert_evento_completo(e)
    assert e["acao"] == "requisicao.rejeitada"
    assert e["resultado"] == "nao_autenticado"
    assert e["autor_id"] is None
    # Entidade normalizada (a mesma das rotas) e id do caminho; o caminho fica em "rota".
    assert e["alvo"] == ENTIDADE_DO_RECURSO[caminho.split("/")[1]]
    assert e["alvo_id"] == (1 if "{" in caminho else None)
    assert e["rota"] == f"{metodo} {preencher(caminho, 1)}"


@pytest.mark.essenciais
def test_todo_recurso_da_api_tem_entidade_na_auditoria():
    """Rota nova num recurso novo sem entrada em ENTIDADE_POR_RECURSO quebra o teste."""
    for _, caminho in rotas_api():
        entidade, _ = entidade_do_caminho(caminho)
        assert entidade != ENTIDADE_DESCONHECIDA, caminho


@pytest.mark.parametrize(
    ("caminho", "esperado"),
    [
        ("/usuarios", ("usuario", None)),
        ("/usuarios/7", ("usuario", 7)),
        ("/solicitacoes-servico/5/ordens-servico", ("solicitacao_servico", 5)),
        ("/preventivas/3/concluir", ("preventiva", 3)),
        ("/auth/login", ("usuario", None)),
        ("/usuarios/abc", ("usuario", None)),
        ("/usuarios/0", ("usuario", None)),
        ("/usuarios/-1", ("usuario", None)),
        ("/usuarios/2147483648", ("usuario", None)),
        ("/usuarios/99999999999999999999999", ("usuario", None)),
        ("/usuarios/٣", ("usuario", None)),  # dígito arábico: isdigit() mas não ASCII
        ("/", (ENTIDADE_DESCONHECIDA, None)),
        ("/nao-existe/1", (ENTIDADE_DESCONHECIDA, 1)),
    ],
)
def test_entidade_do_caminho(caminho, esperado):
    assert entidade_do_caminho(caminho) == esperado


def test_rejeicao_em_caminho_inexistente_registra_entidade_desconhecida(client, auth, audit_log):  # noqa: F811
    r = client.post("/nao-existe/1", json={}, headers=auth("G001"))
    assert r.status_code == 404
    [e] = eventos(audit_log)
    assert (e["acao"], e["alvo"], e["alvo_id"], e["rota"]) == ("requisicao.rejeitada", ENTIDADE_DESCONHECIDA, 1, "POST /nao-existe/1")
    assert e["resultado"] == "nao_encontrado"


ESCRITAS_RESTRITAS = [
    (m, c, p) for (m, c) in ESCRITAS for p in sorted(set(PERFIS) - MATRIZ[(m, c)])[:1]
]


@pytest.mark.parametrize(("metodo", "caminho", "perfil"), ESCRITAS_RESTRITAS)
def test_escrita_proibida_registra_quem_tentou(client, auth, cenario, audit_log, metodo, caminho, perfil):  # noqa: F811
    matricula = PERFIS[perfil]
    r = chamar(client, metodo, preencher(caminho, 1), headers=auth(matricula), corpo={})
    assert r.status_code == 403
    [e] = eventos(audit_log)
    _assert_evento_completo(e)
    assert (e["resultado"], e["autor_id"], e["autor_perfil"]) == ("proibido", cenario[matricula], perfil)


def test_escrita_com_corpo_invalido_registra_invalido(client, auth, cenario, audit_log):  # noqa: F811
    client.post("/setores", json={"nome_setor": ""}, headers=auth("G001"))
    [e] = eventos(audit_log)
    assert (e["acao"], e["resultado"], e["autor_id"]) == ("requisicao.rejeitada", "invalido", cenario["G001"])


def test_leitura_nao_gera_registro(client, auth, audit_log):
    client.get("/perfis", headers=auth("G001"))
    client.get("/perfis")
    assert eventos(audit_log) == []


def test_erro_500_gera_registro_e_resposta_generica(session_factory, auth, cenario, audit_log, monkeypatch):  # noqa: F811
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
    [e] = eventos(audit_log)
    assert (e["resultado"], e["status_http"], e["autor_id"]) == ("erro", 500, cenario["G001"])


# ---------------------------------------------------------------------------
# Login: sucesso e toda falha registram, com o login MASCARADO
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("identificador", "senha", "resultado", "matricula", "mascarado"),
    [
        ("gerente@teste.local", SENHA_TESTE, "sucesso", "G001", "g***@teste.local"),
        ("G001", "senha-errada-999", "senha_invalida", "G001", "G***1"),
        ("ninguem@teste.local", SENHA_TESTE, "usuario_inexistente", None, "n***@teste.local"),
        ("inativo@teste.local", SENHA_TESTE, "usuario_inativo", "I001", "i***@teste.local"),
    ],
)
@pytest.mark.essenciais
def test_login_gera_registro(client, cenario, audit_log, identificador, senha, resultado, matricula, mascarado):  # noqa: F811
    login(client, identificador, senha)
    [e] = eventos(audit_log)
    _assert_evento_completo(e)
    assert (e["acao"], e["alvo"], e["resultado"], e["login"]) == ("auth.login", "usuario", resultado, mascarado)
    assert e["autor_id"] == (cenario[matricula] if matricula else None)
    assert e["alvo_id"] == e["autor_id"]
    assert identificador not in audit_log.text or identificador == mascarado


def test_login_bloqueado_e_invalido_registram(client, audit_log):
    for _ in range(5):
        login(client, "G001", "senha-errada-999")
    login(client, "G001")
    client.post("/auth/login", json={"login": "G001"})  # 422
    evts = eventos(audit_log)
    assert [e["resultado"] for e in evts] == ["senha_invalida"] * 5 + ["bloqueado", "invalido"]
    assert evts[-1]["acao"] == "requisicao.rejeitada"
    assert (evts[-1]["alvo"], evts[-1]["rota"]) == ("usuario", "POST /auth/login")


# ---------------------------------------------------------------------------
# Nenhum segredo nem dado pessoal em claro no log
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_auditoria_sem_segredos_nem_dados_pessoais(client, auth, cenario, audit_log):  # noqa: F811
    token = login(client, "gerente@teste.local").json()["access_token"]
    cabecalho = {"Authorization": f"Bearer {token}"}
    nova = "senha-nova-super-secreta-1"
    corpo = corpo_valido(("POST", "/usuarios"), cenario) | {"senha": nova}
    criado = client.post("/usuarios", json=corpo, headers=cabecalho).json()
    client.patch(f"/usuarios/{criado['id']}", json={"senha": nova + "x"}, headers=cabecalho)
    login(client, "novo@teste.local", nova + "x")
    login(client, "T900", "errada-errada")
    client.post("/solicitacoes-servico/1/ordens-servico", json=OS_VALIDA | {"descricao_execucao": "texto-do-corpo"}, headers=cabecalho)

    texto = audit_log.text
    for proibido in (
        SENHA_TESTE, nova, nova + "x", "errada-errada", "$2b$", token, "Bearer",
        "gerente@teste.local", "novo@teste.local", "T900", "texto-do-corpo", "senha_hash",
    ):
        assert proibido not in texto, proibido
    assert '"campos": ["senha"]' in texto  # só o NOME do campo alterado
