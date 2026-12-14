"""Solicitações de serviço, OS e aceite técnico (RF02, RF13, RN-020) e GET /perfis.
SQLite em memória (ver conftest). Usuários semeados: G001 Gerente, C001 Coordenador,
S001 Supervisor, T001 Técnico; aqui se somam T002 (Técnico) e TI01 (Técnico inativo)."""

import json
import logging

import pytest
from sqlalchemy import select

from app.models import Perfil, PerfilNome, Reservatorio, SetorPlanta, SolicitacaoServico, Usuario


@pytest.fixture
def base(session_factory):
    """Reservatórios TQ-01 e TQ-02 e os ids dos usuários por matrícula."""
    with session_factory() as s:
        tecnico = s.scalar(select(Perfil).where(Perfil.nome_perfil == PerfilNome.TECNICO.value))
        for matricula, ativo in (("T002", True), ("TI01", False)):
            s.add(
                Usuario(
                    perfil_id=tecnico.id_perfil,
                    matricula=matricula,
                    nome_usuario=f"Usuário {matricula}",
                    cargo="Técnico",
                    email_usuario=f"{matricula.lower()}@teste.local",
                    senha_hash="hash-ficticio",
                    ativo=ativo,
                )
            )
        setor = SetorPlanta(nome_setor="Utilidades")
        s.add(setor)
        s.flush()
        tq1 = Reservatorio(setor_id=setor.id_setor, tag_ativo="TQ-01", nome_reservatorio="Tanque 1")
        tq2 = Reservatorio(setor_id=setor.id_setor, tag_ativo="TQ-02", nome_reservatorio="Tanque 2")
        s.add_all([tq1, tq2])
        s.commit()
        ids = {u.matricula: u.id_usuario for u in s.scalars(select(Usuario))}
        ids.update(tq1=tq1.id_reservatorio, tq2=tq2.id_reservatorio)
        return ids


OS_VALIDA = {
    "tipo_manutencao": "Corretiva",
    "descricao_execucao": "Troca do selo mecânico da bomba",
    "pecas_utilizadas": "1 selo mecânico",
    "data_execucao": "2026-12-05",
    "hora_inicio": "08:00",
    "hora_fim": "10:30",
}


def criar_ss(client, auth, reservatorio_id, quem="S001", **extra):
    corpo = {"reservatorio_id": reservatorio_id, "descricao_problema": "Vazamento na bomba"} | extra
    r = client.post("/solicitacoes-servico", json=corpo, headers=auth(quem))
    assert r.status_code == 201, r.text
    return r.json()


def atribuir(client, auth, ss_id, tecnico_id, quem="C001"):
    return client.post(
        f"/solicitacoes-servico/{ss_id}/atribuir", json={"tecnico_responsavel_id": tecnico_id}, headers=auth(quem)
    )


def iniciar(client, auth, ss_id, quem="T001"):
    return client.post(f"/solicitacoes-servico/{ss_id}/iniciar", headers=auth(quem))


def registrar_os(client, auth, ss_id, quem="T001", **extra):
    return client.post(f"/solicitacoes-servico/{ss_id}/ordens-servico", json=OS_VALIDA | extra, headers=auth(quem))


def validar(client, auth, ss_id, aprovado, quem="S001", **extra):
    return client.post(
        f"/solicitacoes-servico/{ss_id}/validar", json={"aprovado": aprovado} | extra, headers=auth(quem)
    )


def ss_aguardando_validacao(client, auth, base, tecnico="T001", reservatorio="tq1", **os_extra):
    """Leva uma nova SS até Aguardando Validação; devolve (ss, os)."""
    ss = criar_ss(client, auth, base[reservatorio])
    assert atribuir(client, auth, ss["id"], base[tecnico]).status_code == 200
    assert iniciar(client, auth, ss["id"], quem=tecnico).status_code == 200
    r = registrar_os(client, auth, ss["id"], quem=tecnico, **os_extra)
    assert r.status_code == 201, r.text
    return ss, r.json()


def _status(client, auth, ss_id):
    return client.get(f"/solicitacoes-servico/{ss_id}", headers=auth("G001")).json()["status"]


# ---------------------------------------------------------------------------
# 401 sem token e 403 com perfil errado, em todas as rotas
# ---------------------------------------------------------------------------
@pytest.fixture
def alvos(client, auth, base):
    em_analise = criar_ss(client, auth, base["tq1"])
    atribuir(client, auth, em_analise["id"], base["T001"])
    em_execucao = criar_ss(client, auth, base["tq1"])
    atribuir(client, auth, em_execucao["id"], base["T001"])
    iniciar(client, auth, em_execucao["id"])
    aguardando, os_ = ss_aguardando_validacao(client, auth, base)
    return {"analise": em_analise["id"], "execucao": em_execucao["id"], "aguardando": aguardando["id"], "os": os_["id"]}


def _rotas(base, a):
    nova = {"reservatorio_id": base["tq1"], "descricao_problema": "x"}
    return [
        # (método, caminho, corpo, matrícula SEM permissão; None = qualquer autenticado)
        ("GET", "/perfis", None, None),
        ("POST", "/solicitacoes-servico", nova, "T001"),
        ("GET", "/solicitacoes-servico", None, None),
        ("GET", f"/solicitacoes-servico/{a['analise']}", None, None),
        ("PATCH", f"/solicitacoes-servico/{a['analise']}", {"prioridade": "Alta"}, "T001"),
        ("POST", f"/solicitacoes-servico/{a['analise']}/atribuir", {"tecnico_responsavel_id": base["T001"]}, "T001"),
        ("POST", f"/solicitacoes-servico/{a['analise']}/iniciar", None, "G001"),
        ("POST", f"/solicitacoes-servico/{a['execucao']}/ordens-servico", OS_VALIDA, "C001"),
        ("POST", f"/solicitacoes-servico/{a['aguardando']}/validar", {"aprovado": True}, "G001"),
        ("POST", f"/solicitacoes-servico/{a['aguardando']}/validar", {"aprovado": True}, "T001"),
        ("GET", "/ordens-servico", None, None),
        ("GET", f"/ordens-servico/{a['os']}", None, None),
    ]


def test_sem_token_401(client, base, alvos):
    for metodo, caminho, corpo, _ in _rotas(base, alvos):
        r = client.request(metodo, caminho, json=corpo)
        assert r.status_code == 401, (metodo, caminho)
        r = client.request(metodo, caminho, json=corpo, headers={"Authorization": "Bearer invalido"})
        assert r.status_code == 401, (metodo, caminho)


def test_perfil_errado_403(client, auth, base, alvos):
    for metodo, caminho, corpo, matricula in _rotas(base, alvos):
        if matricula is not None:
            r = client.request(metodo, caminho, json=corpo, headers=auth(matricula))
            assert r.status_code == 403, (metodo, caminho, matricula, r.text)
    # Nada mudou com as tentativas negadas.
    assert _status(client, auth, alvos["analise"]) == "Em Análise"
    assert _status(client, auth, alvos["execucao"]) == "Em Execução"
    assert _status(client, auth, alvos["aguardando"]) == "Aguardando Validação"


# ---------------------------------------------------------------------------
# GET /perfis
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("matricula", ["G001", "C001", "S001", "T001"])
def test_listar_perfis(client, auth, matricula):
    r = client.get("/perfis", headers=auth(matricula))
    assert r.status_code == 200
    corpo = r.json()
    assert [p["nome_perfil"] for p in corpo] == ["Gerente", "Coordenador", "Supervisor", "Técnico"]
    assert set(corpo[0]) == {"id_perfil", "nome_perfil", "descricao_perfil"}


# ---------------------------------------------------------------------------
# Abertura e edição
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("matricula", ["G001", "C001", "S001"])
def test_criar_solicitacao_201(client, auth, base, matricula):
    corpo = criar_ss(client, auth, base["tq1"], quem=matricula)
    assert corpo["solicitante_id"] == base[matricula]  # sempre o usuário autenticado
    assert corpo["status"] == "Aberta"
    assert corpo["prioridade"] == "Média"
    assert corpo["tipo_manutencao"] == "Corretiva"
    assert corpo["tecnico_responsavel_id"] is None and corpo["aprovador_id"] is None


def test_criar_solicitacao_com_prioridade_e_tipo(client, auth, base):
    corpo = criar_ss(client, auth, base["tq2"], prioridade="Crítica", tipo_manutencao="Preditiva")
    assert (corpo["prioridade"], corpo["tipo_manutencao"], corpo["reservatorio_id"]) == (
        "Crítica",
        "Preditiva",
        base["tq2"],
    )


def test_criar_solicitacao_reservatorio_inexistente_404(client, auth, base):
    r = client.post(
        "/solicitacoes-servico", json={"reservatorio_id": 999, "descricao_problema": "x"}, headers=auth("S001")
    )
    assert r.status_code == 404


@pytest.mark.parametrize(
    "extra",
    [
        {"descricao_problema": "   "},
        {"prioridade": "Urgente"},
        {"tipo_manutencao": "Melhoria"},  # Melhoria só existe na OS
        {"solicitante_id": 1},  # solicitante vem do token, nunca do corpo
        {"status": "Concluída"},
        {"aprovador_id": 1},
    ],
)
def test_criar_solicitacao_invalida_422(client, auth, base, extra):
    corpo = {"reservatorio_id": base["tq1"], "descricao_problema": "Vazamento"} | extra
    assert client.post("/solicitacoes-servico", json=corpo, headers=auth("S001")).status_code == 422


def test_atualizar_solicitacao_aberta_e_em_analise(client, auth, base):
    ss = criar_ss(client, auth, base["tq1"])
    r = client.patch(f"/solicitacoes-servico/{ss['id']}", json={"prioridade": "Alta"}, headers=auth("G001"))
    assert r.status_code == 200 and r.json()["prioridade"] == "Alta"
    atribuir(client, auth, ss["id"], base["T001"])
    r = client.patch(
        f"/solicitacoes-servico/{ss['id']}",
        json={"descricao_problema": "Vazamento e ruído", "tipo_manutencao": "Preventiva"},
        headers=auth("S001"),
    )
    assert r.status_code == 200
    assert (r.json()["descricao_problema"], r.json()["tipo_manutencao"]) == ("Vazamento e ruído", "Preventiva")


@pytest.mark.parametrize(
    "corpo",
    [{}, {"status": "Concluída"}, {"prioridade": None}, {"tecnico_responsavel_id": 1}, {"solicitante_id": 1}],
)
def test_atualizar_solicitacao_invalida_422(client, auth, base, corpo):
    ss = criar_ss(client, auth, base["tq1"])
    assert client.patch(f"/solicitacoes-servico/{ss['id']}", json=corpo, headers=auth("G001")).status_code == 422


def test_atualizar_solicitacao_inexistente_404(client, auth, base):
    r = client.patch("/solicitacoes-servico/999", json={"prioridade": "Alta"}, headers=auth("G001"))
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Fluxo completo, reprovação e regras do aceite técnico
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_fluxo_completo_ate_concluida(client, auth, base):
    ss = criar_ss(client, auth, base["tq2"], prioridade="Alta")
    assert ss["status"] == "Aberta"

    r = atribuir(client, auth, ss["id"], base["T001"])
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["tecnico_responsavel_id"]) == ("Em Análise", base["T001"])

    r = iniciar(client, auth, ss["id"])
    assert r.status_code == 200 and r.json()["status"] == "Em Execução"

    r = registrar_os(client, auth, ss["id"])
    assert r.status_code == 201
    os_ = r.json()
    assert os_["solicitacao_id"] == ss["id"]
    assert os_["reservatorio_id"] == base["tq2"]  # herdado da solicitação
    assert os_["tecnico_executor_id"] == base["T001"]  # usuário autenticado
    assert (os_["hora_inicio"], os_["hora_fim"], os_["data_execucao"]) == ("08:00:00", "10:30:00", "2026-12-05")
    assert os_["pecas_utilizadas"] == "1 selo mecânico"
    assert _status(client, auth, ss["id"]) == "Aguardando Validação"

    r = validar(client, auth, ss["id"], True, observacao="Nível normalizado")
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["aprovador_id"]) == ("Concluída", base["S001"])


@pytest.mark.essenciais
def test_reprovacao_volta_para_em_execucao(client, auth, base):
    ss, _ = ss_aguardando_validacao(client, auth, base)
    r = validar(client, auth, ss["id"], False, quem="C001", observacao="Refazer o aperto")
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["aprovador_id"]) == ("Em Execução", None)

    # Nova OS e nova validação, agora aprovada pelo Coordenador.
    assert registrar_os(client, auth, ss["id"], descricao_execucao="Reaperto feito").status_code == 201
    r = validar(client, auth, ss["id"], True, quem="C001")
    assert (r.json()["status"], r.json()["aprovador_id"]) == ("Concluída", base["C001"])
    oss = client.get("/ordens-servico", headers=auth("G001")).json()
    assert oss["total"] == 2


@pytest.mark.essenciais
def test_executor_nao_valida_a_propria_os(client, auth, base, session_factory):
    ss, _ = ss_aguardando_validacao(client, auth, base)
    # O técnico que executou passa a Supervisor e tenta aprovar o próprio serviço.
    with session_factory() as s:
        supervisor = s.scalar(select(Perfil).where(Perfil.nome_perfil == PerfilNome.SUPERVISOR.value))
        s.get(Usuario, base["T001"]).perfil_id = supervisor.id_perfil
        s.commit()
    for aprovado in (True, False):
        r = validar(client, auth, ss["id"], aprovado, quem="T001")
        assert r.status_code == 403, r.text
    assert _status(client, auth, ss["id"]) == "Aguardando Validação"


@pytest.mark.essenciais
def test_transicoes_invalidas_409(client, auth, base):
    ss = criar_ss(client, auth, base["tq1"])
    assert validar(client, auth, ss["id"], True).status_code == 409  # Aberta

    atribuir(client, auth, ss["id"], base["T001"])  # Em Análise
    assert registrar_os(client, auth, ss["id"]).status_code == 409
    assert validar(client, auth, ss["id"], True).status_code == 409

    iniciar(client, auth, ss["id"])  # Em Execução
    assert iniciar(client, auth, ss["id"]).status_code == 409
    assert atribuir(client, auth, ss["id"], base["T002"]).status_code == 409
    assert client.patch(
        f"/solicitacoes-servico/{ss['id']}", json={"prioridade": "Baixa"}, headers=auth("G001")
    ).status_code == 409
    assert validar(client, auth, ss["id"], True).status_code == 409

    registrar_os(client, auth, ss["id"])  # Aguardando Validação
    assert iniciar(client, auth, ss["id"]).status_code == 409  # não pula a validação
    assert registrar_os(client, auth, ss["id"]).status_code == 409

    validar(client, auth, ss["id"], True)  # Concluída
    assert validar(client, auth, ss["id"], True).status_code == 409
    assert validar(client, auth, ss["id"], False).status_code == 409  # não reabre
    assert iniciar(client, auth, ss["id"]).status_code == 409
    assert _status(client, auth, ss["id"]) == "Concluída"


def test_aguardando_pecas_sem_rota_fica_parada_409(client, auth, base, session_factory):
    ss = criar_ss(client, auth, base["tq1"])
    atribuir(client, auth, ss["id"], base["T001"])
    with session_factory() as s:
        s.get(SolicitacaoServico, ss["id"]).status = "Aguardando Peças"
        s.commit()
    assert iniciar(client, auth, ss["id"]).status_code == 409
    assert registrar_os(client, auth, ss["id"]).status_code == 409


@pytest.mark.essenciais
def test_so_o_tecnico_responsavel_inicia_e_registra(client, auth, base):
    ss = criar_ss(client, auth, base["tq1"])
    atribuir(client, auth, ss["id"], base["T001"])
    # Gestor vê a SS, mas não é o responsável: 403. Outro técnico nem a enxerga: 404.
    assert iniciar(client, auth, ss["id"], quem="S001").status_code == 403
    assert iniciar(client, auth, ss["id"], quem="T002").status_code == 404
    iniciar(client, auth, ss["id"])
    assert registrar_os(client, auth, ss["id"], quem="G001").status_code == 403
    assert registrar_os(client, auth, ss["id"], quem="T002").status_code == 404
    assert _status(client, auth, ss["id"]) == "Em Execução"


def test_atribuir_tecnico_invalido(client, auth, base):
    ss = criar_ss(client, auth, base["tq1"])
    assert atribuir(client, auth, ss["id"], 999).status_code == 404
    assert atribuir(client, auth, ss["id"], base["S001"]).status_code == 422  # não é Técnico
    assert atribuir(client, auth, ss["id"], base["TI01"]).status_code == 422  # inativo
    assert atribuir(client, auth, 999, base["T001"]).status_code == 404
    assert _status(client, auth, ss["id"]) == "Aberta"


def test_reatribuir_em_analise(client, auth, base):
    ss = criar_ss(client, auth, base["tq1"])
    atribuir(client, auth, ss["id"], base["T001"])
    r = atribuir(client, auth, ss["id"], base["T002"], quem="S001")
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["tecnico_responsavel_id"]) == ("Em Análise", base["T002"])
    assert iniciar(client, auth, ss["id"], quem="T001").status_code == 404
    assert iniciar(client, auth, ss["id"], quem="T002").status_code == 200


@pytest.mark.parametrize(
    "extra",
    [
        {"hora_inicio": "10:00", "hora_fim": "09:59"},
        {"hora_inicio": "25:00"},
        {"tipo_manutencao": "Emergencial"},
        {"descricao_execucao": ""},
        {"tecnico_executor_id": 1},  # executor vem do token
        {"reservatorio_id": 1},  # herdado da solicitação
    ],
)
def test_registrar_os_invalida_422(client, auth, base, extra):
    ss = criar_ss(client, auth, base["tq1"])
    atribuir(client, auth, ss["id"], base["T001"])
    iniciar(client, auth, ss["id"])
    assert registrar_os(client, auth, ss["id"], **extra).status_code == 422
    assert _status(client, auth, ss["id"]) == "Em Execução"


def test_registrar_os_hora_fim_igual_inicio_e_sem_pecas(client, auth, base):
    ss = criar_ss(client, auth, base["tq1"])
    atribuir(client, auth, ss["id"], base["T001"])
    iniciar(client, auth, ss["id"])
    corpo = {k: v for k, v in OS_VALIDA.items() if k != "pecas_utilizadas"} | {"hora_fim": "08:00"}
    r = client.post(f"/solicitacoes-servico/{ss['id']}/ordens-servico", json=corpo, headers=auth("T001"))
    assert r.status_code == 201 and r.json()["pecas_utilizadas"] is None


def test_validar_corpo_invalido_422(client, auth, base):
    ss, _ = ss_aguardando_validacao(client, auth, base)
    assert validar(client, auth, ss["id"], "talvez").status_code == 422
    r = client.post(f"/solicitacoes-servico/{ss['id']}/validar", json={}, headers=auth("S001"))
    assert r.status_code == 422
    assert validar(client, auth, ss["id"], True, aprovador_id=1).status_code == 422
    assert validar(client, auth, 999, True).status_code == 404


# ---------------------------------------------------------------------------
# Visibilidade, paginação e filtros
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_tecnico_ve_so_o_que_e_dele(client, auth, base):
    minha, minha_os = ss_aguardando_validacao(client, auth, base, tecnico="T001")
    outra, outra_os = ss_aguardando_validacao(client, auth, base, tecnico="T002")
    sem_tecnico = criar_ss(client, auth, base["tq1"])

    lista = client.get("/solicitacoes-servico", headers=auth("T001")).json()
    assert [i["id"] for i in lista["items"]] == [minha["id"]] and lista["total"] == 1
    # Filtrar por outro técnico não fura a regra.
    r = client.get("/solicitacoes-servico", params={"tecnico_responsavel_id": base["T002"]}, headers=auth("T001"))
    assert r.json()["total"] == 0
    assert client.get(f"/solicitacoes-servico/{minha['id']}", headers=auth("T001")).status_code == 200
    assert client.get(f"/solicitacoes-servico/{outra['id']}", headers=auth("T001")).status_code == 404
    assert client.get(f"/solicitacoes-servico/{sem_tecnico['id']}", headers=auth("T001")).status_code == 404

    oss = client.get("/ordens-servico", headers=auth("T001")).json()
    assert [o["id"] for o in oss["items"]] == [minha_os["id"]]
    assert client.get(f"/ordens-servico/{minha_os['id']}", headers=auth("T001")).status_code == 200
    assert client.get(f"/ordens-servico/{outra_os['id']}", headers=auth("T001")).status_code == 404

    for gestor in ("G001", "C001", "S001"):
        assert client.get("/solicitacoes-servico", headers=auth(gestor)).json()["total"] == 3
        assert client.get("/ordens-servico", headers=auth(gestor)).json()["total"] == 2
        assert client.get(f"/ordens-servico/{outra_os['id']}", headers=auth(gestor)).status_code == 200


def test_listar_solicitacoes_paginacao_e_filtros(client, auth, base):
    a = criar_ss(client, auth, base["tq1"], prioridade="Alta")
    b = criar_ss(client, auth, base["tq2"], prioridade="Baixa")
    c = criar_ss(client, auth, base["tq1"], prioridade="Alta")
    atribuir(client, auth, c["id"], base["T002"])

    def ids(**params):
        r = client.get("/solicitacoes-servico", params=params, headers=auth("G001"))
        assert r.status_code == 200, r.text
        return [i["id"] for i in r.json()["items"]]

    pagina = client.get("/solicitacoes-servico", params={"page": 2, "page_size": 2}, headers=auth("G001")).json()
    assert (pagina["page"], pagina["page_size"], pagina["total"]) == (2, 2, 3)
    assert [i["id"] for i in pagina["items"]] == [c["id"]]
    assert ids(prioridade="Alta") == [a["id"], c["id"]]
    assert ids(reservatorio_id=base["tq2"]) == [b["id"]]
    assert ids(status="Em Análise") == [c["id"]]
    assert ids(status="Aberta", reservatorio_id=base["tq1"]) == [a["id"]]
    assert ids(tecnico_responsavel_id=base["T002"]) == [c["id"]]


@pytest.mark.parametrize(
    "params", [{"page": 0}, {"page_size": 101}, {"status": "Cancelada"}, {"prioridade": "Urgente"}]
)
def test_listar_solicitacoes_parametros_invalidos_422(client, auth, base, params):
    assert client.get("/solicitacoes-servico", params=params, headers=auth("G001")).status_code == 422


def test_listar_ordens_filtros(client, auth, base):
    _, os1 = ss_aguardando_validacao(client, auth, base, tecnico="T001", reservatorio="tq1", data_execucao="2026-11-01")
    _, os2 = ss_aguardando_validacao(client, auth, base, tecnico="T002", reservatorio="tq2", data_execucao="2026-12-01")
    _, os3 = ss_aguardando_validacao(client, auth, base, tecnico="T001", reservatorio="tq2", data_execucao="2026-12-03")

    def ids(**params):
        r = client.get("/ordens-servico", params=params, headers=auth("C001"))
        assert r.status_code == 200, r.text
        return [o["id"] for o in r.json()["items"]]

    assert ids() == [os1["id"], os2["id"], os3["id"]]  # por data de execução
    assert ids(reservatorio_id=base["tq2"]) == [os2["id"], os3["id"]]
    assert ids(tecnico_executor_id=base["T001"]) == [os1["id"], os3["id"]]
    assert ids(data_inicial="2026-12-01") == [os2["id"], os3["id"]]
    assert ids(data_final="2026-12-01") == [os1["id"], os2["id"]]
    assert ids(data_inicial="2026-12-02", data_final="2026-12-03") == [os3["id"]]
    assert ids(page_size=1, page=3) == [os3["id"]]
    r = client.get(
        "/ordens-servico", params={"data_inicial": "2026-12-02", "data_final": "2026-12-01"}, headers=auth("C001")
    )
    assert r.status_code == 422
    assert client.get("/ordens-servico/999", headers=auth("G001")).status_code == 404


# ---------------------------------------------------------------------------
# Sem segredos nas respostas nem na auditoria
# ---------------------------------------------------------------------------
def test_senha_hash_nunca_aparece(client, auth, base):
    ss, os_ = ss_aguardando_validacao(client, auth, base)
    respostas = [
        client.get("/perfis", headers=auth("G001")),
        client.get("/solicitacoes-servico", headers=auth("G001")),
        client.get(f"/solicitacoes-servico/{ss['id']}", headers=auth("T001")),
        client.get("/ordens-servico", headers=auth("S001")),
        client.get(f"/ordens-servico/{os_['id']}", headers=auth("T001")),
        validar(client, auth, ss["id"], True),
    ]
    for r in respostas:
        assert r.status_code == 200
        assert "senha" not in r.text and "hash" not in r.text


@pytest.fixture
def audit_log(caplog):
    logger = logging.getLogger("thaf.auditoria")
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


def test_auditoria_do_fluxo(client, auth, base, audit_log):
    ss, os_ = ss_aguardando_validacao(client, auth, base)
    validar(client, auth, ss["id"], False, observacao="Texto livre que não vai para o log")
    iniciar(client, auth, ss["id"], quem="G001")  # 403: não é o responsável
    eventos = [json.loads(r.getMessage()) for r in audit_log.records if r.name == "thaf.auditoria"]
    resumo = [(e["acao"], e["alvo_id"], e["resultado"]) for e in eventos]
    assert resumo == [
        ("solicitacao.criar", ss["id"], "sucesso"),
        ("solicitacao.atribuir", ss["id"], "sucesso"),
        ("solicitacao.iniciar", ss["id"], "sucesso"),
        ("ordem_servico.registrar", os_["id"], "sucesso"),
        ("solicitacao.reprovar", ss["id"], "sucesso"),
        ("solicitacao.iniciar", ss["id"], "proibido"),
    ]
    assert all(e["autor_id"] and e["ip"] for e in eventos)
    texto = " ".join(r.getMessage() for r in audit_log.records)
    assert "Texto livre" not in texto and "senha" not in texto and "Bearer" not in texto
