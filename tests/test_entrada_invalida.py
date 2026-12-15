"""Entrada inválida (T04-S3-A, passo 1d): 422 para corpo e parâmetros inválidos, 404 para id
inexistente em toda rota com id, 409 para transição de estado inválida. SQLite em memória."""

from datetime import date

import pytest
from sqlalchemy import select

from app.main import TAMANHO_MAXIMO_CORPO
from app.models import ID_MAXIMO, PlanoManutencaoPreventiva, SolicitacaoServico, Usuario
from tests.apoio import (
    MATRIZ,
    OS_VALIDA,
    PERFIS,
    cenario,  # noqa: F401 (fixture)
    chamar,
    corpo_valido,
    perfil_autorizado,
    preencher,
)

GIGANTE = "x" * 5001

USUARIO = {
    "perfil_id": 1,
    "matricula": "Z001",
    "nome_usuario": "Usuário Z",
    "cargo": "Cargo",
    "email_usuario": "z@teste.local",
    "senha": "senha-valida-123",
}

CORPOS_INVALIDOS = [
    # (método, caminho, perfil, corpo, motivo)
    ("POST", "/usuarios", "G001", {k: v for k, v in USUARIO.items() if k != "senha"}, "obrigatório ausente"),
    ("POST", "/usuarios", "G001", USUARIO | {"perfil_id": "abc"}, "tipo errado"),
    ("POST", "/usuarios", "G001", USUARIO | {"perfil_id": ID_MAXIMO + 1}, "id acima do INT"),
    ("POST", "/usuarios", "G001", USUARIO | {"nome_usuario": GIGANTE}, "string gigante"),
    ("POST", "/usuarios", "G001", USUARIO | {"turno": "Madrugada"}, "enum inválido"),
    ("POST", "/usuarios", "G001", USUARIO | {"email_usuario": "sem-arroba"}, "e-mail inválido"),
    ("POST", "/usuarios", "G001", USUARIO | {"senha": "curta"}, "senha curta"),
    ("POST", "/usuarios", "G001", USUARIO | {"senha": "ç" * 37}, "senha acima de 72 bytes"),
    ("POST", "/usuarios", "G001", USUARIO | {"nome_usuario": None}, "null"),
    ("POST", "/usuarios", "G001", [USUARIO], "lista no lugar de objeto"),
    ("PATCH", "/usuarios/1", "G001", {}, "PATCH vazio"),
    ("PATCH", "/usuarios/1", "G001", {"ativo": "talvez"}, "bool inválido"),
    ("PATCH", "/usuarios/1", "G001", {"nome_usuario": None}, "null em campo obrigatório"),
    ("POST", "/setores", "G001", {"nome_setor": "x" * 101}, "string gigante"),
    ("POST", "/setores", "G001", {"nome_setor": "Ok", "descricao_setor": GIGANTE}, "texto livre gigante"),
    ("POST", "/setores", "G001", {"nome_setor": "   "}, "só espaços"),
    ("PATCH", "/setores/1", "G001", {"descricao_setor": GIGANTE}, "texto livre gigante"),
    ("POST", "/reservatorios", "G001", {"setor_id": 1, "tag_ativo": "T", "nome_reservatorio": "R", "capacidade_maxima_litros": -1}, "negativo"),
    ("POST", "/reservatorios", "G001", {"setor_id": 1, "tag_ativo": "T", "nome_reservatorio": "R", "nivel_alerta_maximo_pct": 101}, "acima de 100"),
    ("POST", "/reservatorios", "G001", {"setor_id": 1, "tag_ativo": "T", "nome_reservatorio": "R", "status_operacional": "Ligado"}, "enum inválido"),
    ("POST", "/reservatorios", "G001", {"setor_id": 1, "tag_ativo": "x" * 21, "nome_reservatorio": "R"}, "tag gigante"),
    ("POST", "/solicitacoes-servico", "S001", {"reservatorio_id": 1, "descricao_problema": GIGANTE}, "string gigante"),
    ("POST", "/solicitacoes-servico", "S001", {"reservatorio_id": 1, "descricao_problema": "x", "prioridade": "Urgente"}, "enum inválido"),
    ("POST", "/solicitacoes-servico", "S001", {"reservatorio_id": 1, "descricao_problema": "x", "tipo_manutencao": "Emergencial"}, "tipo inexistente"),
    ("POST", "/solicitacoes-servico", "S001", {"descricao_problema": "x"}, "obrigatório ausente"),
    ("POST", "/solicitacoes-servico/1/atribuir", "C001", {"tecnico_responsavel_id": "T001"}, "tipo errado"),
    ("POST", "/solicitacoes-servico/1/validar", "S001", {"aprovado": True, "observacao": "x" * 501}, "observação gigante"),
    ("POST", "/solicitacoes-servico/1/validar", "S001", {}, "obrigatório ausente"),
    ("POST", "/solicitacoes-servico/1/ordens-servico", "T001", OS_VALIDA | {"hora_inicio": "25:00"}, "hora inválida"),
    ("POST", "/solicitacoes-servico/1/ordens-servico", "T001", OS_VALIDA | {"data_execucao": "2026-02-30"}, "data inválida"),
    ("POST", "/solicitacoes-servico/1/ordens-servico", "T001", OS_VALIDA | {"hora_fim": "07:00"}, "fim antes do início"),
    ("POST", "/solicitacoes-servico/1/ordens-servico", "T001", OS_VALIDA | {"pecas_utilizadas": GIGANTE}, "string gigante"),
    ("POST", "/preventivas", "G001", {"reservatorio_id": 1, "codigo_pmp": "P", "titulo_atividade": "T", "frequencia": "Diária", "data_proxima_execucao": "2026-12-20"}, "frequência inexistente"),
    ("POST", "/preventivas", "G001", {"reservatorio_id": 1, "codigo_pmp": "P", "titulo_atividade": "T", "frequencia": "Mensal", "data_proxima_execucao": "2026-12-20", "descricao_atividade": GIGANTE}, "texto livre gigante"),
    ("PATCH", "/preventivas/1", "G001", {"status": "Cancelada"}, "status inexistente"),
    ("POST", "/auth/login", None, {"login": "G001"}, "senha ausente"),
    ("POST", "/auth/login", None, {"login": "G001", "password": "x" * 73}, "senha gigante"),
    ("POST", "/auth/login", None, {"login": "x" * 101, "password": "qualquer-coisa"}, "login gigante"),
    ("POST", "/auth/login", None, {"login": 123, "password": "qualquer-coisa"}, "tipo errado"),
]


@pytest.mark.parametrize(("metodo", "caminho", "quem", "corpo", "motivo"), CORPOS_INVALIDOS, ids=lambda v: v if isinstance(v, str) and len(v) < 40 else None)
def test_corpo_invalido_422(client, auth, metodo, caminho, quem, corpo, motivo):
    r = client.request(metodo, caminho, json=corpo, headers=auth(quem) if quem else None)
    assert r.status_code == 422, f"{motivo}: {r.status_code} {r.text[:200]}"
    assert isinstance(r.json()["detail"], list)


@pytest.mark.parametrize("conteudo", [b"{nao e json", b"", b"null", b'"texto"'])
def test_corpo_que_nao_e_objeto_json_422(client, auth, conteudo):
    r = client.post("/setores", content=conteudo, headers=auth("G001") | {"content-type": "application/json"})
    assert r.status_code == 422


def test_corpo_acima_do_limite_413(client, auth):
    r = client.post(
        "/setores",
        content=b'{"nome_setor": "' + b"x" * TAMANHO_MAXIMO_CORPO + b'"}',
        headers=auth("G001") | {"content-type": "application/json"},
    )
    assert r.status_code == 413


PARAMETROS_INVALIDOS = [
    ("/setores", {"page": 0}),
    ("/setores", {"page": ID_MAXIMO + 1}),
    ("/setores", {"page": "99999999999999999999999"}),  # antes: 500 (estouro no driver)
    ("/setores", {"page_size": 0}),
    ("/setores", {"page_size": 101}),
    ("/usuarios", {"perfil_id": "99999999999999999999999"}),
    ("/usuarios", {"ativo": "talvez"}),
    ("/usuarios", {"q": ""}),
    ("/usuarios", {"q": "x" * 101}),
    ("/reservatorios", {"tag_ativo": "x" * 21}),
    ("/reservatorios", {"setor_id": 0}),
    ("/solicitacoes-servico", {"status": "Cancelada"}),
    ("/ordens-servico", {"data_inicial": "2026-13-01"}),
    ("/ordens-servico", {"data_inicial": "2026-12-10", "data_final": "2026-12-01"}),
    ("/preventivas", {"status": "Cancelada"}),
    ("/preventivas/calendario", {}),
    ("/preventivas/calendario", {"inicio": "2026-01-01", "fim": "2027-12-31"}),
]


@pytest.mark.parametrize(("caminho", "params"), PARAMETROS_INVALIDOS)
def test_parametro_invalido_422(client, auth, caminho, params):
    assert client.get(caminho, params=params, headers=auth("G001")).status_code == 422


ROTAS_COM_ID = sorted(r for r in MATRIZ if "{" in r[1])


@pytest.mark.parametrize(("metodo", "caminho"), ROTAS_COM_ID)
@pytest.mark.parametrize("valor", ["0", "-1", "abc", "1.5", str(ID_MAXIMO + 1), "99999999999999999999999"])
def test_id_fora_do_intervalo_422(client, auth, metodo, caminho, valor):
    quem = PERFIS[perfil_autorizado((metodo, caminho))]
    r = chamar(client, metodo, preencher(caminho, valor), headers=auth(quem), corpo={"x": 1} if metodo == "PATCH" else None)
    assert r.status_code == 422, r.text


@pytest.mark.parametrize(("metodo", "caminho"), ROTAS_COM_ID)
def test_id_inexistente_404(client, auth, cenario, metodo, caminho):  # noqa: F811
    rota = (metodo, caminho)
    quem = "S001" if caminho.endswith("/validar") else PERFIS[perfil_autorizado(rota)]
    r = chamar(client, metodo, preencher(caminho, ID_MAXIMO), headers=auth(quem), corpo=corpo_valido(rota, cenario))
    assert r.status_code == 404, r.text


# ---------------------------------------------------------------------------
# Máquina de estados da solicitação/OS: só as transições previstas passam; o resto é 409
# ---------------------------------------------------------------------------
ESTADOS = ["Aberta", "Em Análise", "Aguardando Peças", "Em Execução", "Aguardando Validação", "Concluída"]
ACOES = {
    # ação: (método, sufixo, quem, corpo, estados em que é permitida)
    "atribuir": ("POST", "/atribuir", "C001", "tecnico", {"Aberta", "Em Análise"}),
    "iniciar": ("POST", "/iniciar", "T001", None, {"Em Análise"}),
    "registrar_os": ("POST", "/ordens-servico", "T001", OS_VALIDA, {"Em Execução"}),
    "aprovar": ("POST", "/validar", "S001", {"aprovado": True}, {"Aguardando Validação"}),
    "reprovar": ("POST", "/validar", "S001", {"aprovado": False}, {"Aguardando Validação"}),
    "editar": ("PATCH", "", "G001", {"prioridade": "Alta"}, {"Aberta", "Em Análise"}),
}


@pytest.mark.parametrize("estado", ESTADOS)
@pytest.mark.parametrize("acao", sorted(ACOES))
def test_maquina_de_estados_da_solicitacao(client, auth, session_factory, cenario, estado, acao):  # noqa: F811
    metodo, sufixo, quem, corpo, permitidos = ACOES[acao]
    with session_factory() as s:
        ss = SolicitacaoServico(
            reservatorio_id=cenario["tq1"],
            solicitante_id=cenario["S001"],
            tecnico_responsavel_id=cenario["T001"],
            descricao_problema="Vazamento",
            status=estado,
        )
        s.add(ss)
        s.commit()
        id_ss = ss.id_ss
    if corpo == "tecnico":
        corpo = {"tecnico_responsavel_id": cenario["T002"]}
    r = chamar(client, metodo, f"/solicitacoes-servico/{id_ss}{sufixo}", headers=auth(quem), corpo=corpo)
    with session_factory() as s:
        depois = s.get(SolicitacaoServico, id_ss).status
    if estado in permitidos:
        assert r.status_code in (200, 201), r.text
    else:
        assert r.status_code == 409, r.text
        assert depois == estado  # nada mudou


@pytest.mark.parametrize(
    ("gravado", "esperado"),
    [("Agendada", 200), ("Em Execução", 200), (None, 200), ("Concluída", 409)],
)
def test_concluir_preventiva_por_estado(client, auth, session_factory, cenario, gravado, esperado):  # noqa: F811
    with session_factory() as s:
        plano = PlanoManutencaoPreventiva(
            reservatorio_id=cenario["tq1"],
            codigo_pmp="PMP-1",
            titulo_atividade="Limpeza",
            frequencia="Mensal",
            data_proxima_execucao=date(2026, 12, 20),
            status=gravado,
        )
        s.add(plano)
        s.commit()
        if gravado is None:  # NULL de fato (o ORM aplicaria o default)
            s.execute(
                PlanoManutencaoPreventiva.__table__.update()
                .where(PlanoManutencaoPreventiva.id_pmp == plano.id_pmp)
                .values(status=None)
            )
            s.commit()
        pmp = plano.id_pmp
    r = client.post(f"/preventivas/{pmp}/concluir", headers=auth("C001"))
    assert r.status_code == esperado, r.text


def test_atribuir_tecnico_invalido_404_e_422(client, auth, session_factory, cenario):  # noqa: F811
    r = client.post("/solicitacoes-servico", json={"reservatorio_id": cenario["tq1"], "descricao_problema": "x"}, headers=auth("C001"))
    ss = r.json()["id"]
    assert client.post(f"/solicitacoes-servico/{ss}/atribuir", json={"tecnico_responsavel_id": ID_MAXIMO}, headers=auth("C001")).status_code == 404
    with session_factory() as s:
        gerente = s.scalar(select(Usuario.id_usuario).where(Usuario.matricula == "G001"))
    assert client.post(f"/solicitacoes-servico/{ss}/atribuir", json={"tecnico_responsavel_id": gerente}, headers=auth("C001")).status_code == 422
