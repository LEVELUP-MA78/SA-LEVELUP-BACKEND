"""Plano preventivo e calendário (RF05). Relógio fixo em 2026-12-07 (override de app.relogio.hoje).
Usuários semeados: G001 Gerente, C001 Coordenador, S001 Supervisor, T001 Técnico; aqui se
somam T002 (Técnico) e TI01 (Técnico inativo)."""

import json
import logging
from datetime import date

import pytest
from sqlalchemy import select

from app.main import app
from app.models import Perfil, PerfilNome, PlanoManutencaoPreventiva, Reservatorio, SetorPlanta, Usuario
from app.preventiva import avancar, ocorrencias, status_efetivo
from app.relogio import hoje

HOJE = date(2026, 12, 7)


@pytest.fixture
def base(client, session_factory):
    app.dependency_overrides[hoje] = lambda: HOJE  # limpo pelo fixture client ao final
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


def novo_plano(base, **extra) -> dict:
    return {
        "reservatorio_id": base["tq1"],
        "codigo_pmp": "PMP-001",
        "titulo_atividade": "Limpeza do reservatório",
        "frequencia": "Semestral",
        "data_proxima_execucao": "2027-01-15",
    } | extra


def criar(client, auth, base, quem="C001", **extra) -> dict:
    r = client.post("/preventivas", json=novo_plano(base, **extra), headers=auth(quem))
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Regras de data (sem banco)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "inicio, frequencia, esperado",
    [
        (date(2026, 12, 7), "Semanal", date(2026, 12, 14)),
        (date(2026, 12, 25), "Quinzenal", date(2027, 1, 8)),
        (date(2026, 12, 15), "Mensal", date(2027, 1, 15)),  # virada de ano
        (date(2026, 1, 31), "Mensal", date(2026, 2, 28)),  # fim de mês
        (date(2028, 1, 31), "Mensal", date(2028, 2, 29)),  # ano bissexto
        (date(2026, 3, 31), "Mensal", date(2026, 4, 30)),
        (date(2026, 8, 31), "Semestral", date(2027, 2, 28)),
        (date(2027, 8, 31), "Semestral", date(2028, 2, 29)),  # bissexto
        (date(2026, 3, 15), "Anual", date(2027, 3, 15)),
        (date(2028, 2, 29), "Anual", date(2029, 2, 28)),  # 29/02 sem par no ano seguinte
    ],
)
def test_avancar_proxima_data(inicio, frequencia, esperado):
    assert avancar(inicio, frequencia) == esperado


def test_avancar_varios_passos_sem_acumular_ajuste():
    assert avancar(date(2026, 1, 31), "Mensal", 2) == date(2026, 3, 31)
    assert avancar(date(2026, 1, 31), "Semanal", 3) == date(2026, 2, 21)


@pytest.mark.parametrize(
    "gravado, data_proxima, esperado",
    [
        ("Agendada", date(2026, 12, 6), "Atrasada"),
        (None, date(2026, 12, 6), "Atrasada"),  # NULL vale como o DEFAULT 'Agendada'
        ("Agendada", HOJE, "Agendada"),  # vence hoje: ainda não está atrasada
        (None, date(2026, 12, 8), "Agendada"),
        ("Em Execução", date(2026, 1, 1), "Em Execução"),
        ("Concluída", date(2026, 1, 1), "Concluída"),
        ("Atrasada", date(2027, 1, 1), "Atrasada"),  # gravado por outro sistema: respeitado
    ],
)
def test_status_efetivo(gravado, data_proxima, esperado):
    assert status_efetivo(gravado, data_proxima, HOJE) == esperado


def test_ocorrencias_expande_a_partir_da_base():
    mensal = list(ocorrencias(date(2026, 1, 31), "Mensal", date(2026, 2, 1), date(2026, 4, 30)))
    assert mensal == [(1, date(2026, 2, 28)), (2, date(2026, 3, 31)), (3, date(2026, 4, 30))]
    semanal = list(ocorrencias(date(2020, 1, 6), "Semanal", date(2026, 12, 1), date(2026, 12, 14)))
    assert [d for _, d in semanal] == [date(2026, 12, 7), date(2026, 12, 14)]
    assert list(ocorrencias(date(2027, 1, 1), "Anual", date(2026, 1, 1), date(2026, 12, 31))) == []
    # Nada antes da base, mesmo com a janela começando antes.
    assert list(ocorrencias(date(2026, 6, 10), "Semestral", date(2026, 1, 1), date(2027, 6, 30))) == [
        (0, date(2026, 6, 10)),
        (1, date(2026, 12, 10)),
        (2, date(2027, 6, 10)),
    ]


# ---------------------------------------------------------------------------
# 401 e 403
# ---------------------------------------------------------------------------
def _rotas(base, plano_id):
    return [
        ("POST", "/preventivas", novo_plano(base, codigo_pmp="PMP-X"), ("S001", "T001")),
        ("GET", "/preventivas", None, ()),
        ("GET", f"/preventivas/{plano_id}", None, ()),
        ("PATCH", f"/preventivas/{plano_id}", {"titulo_atividade": "x"}, ("S001", "T001")),
        ("POST", f"/preventivas/{plano_id}/concluir", None, ("S001", "T002")),
        ("GET", "/preventivas/calendario?inicio=2026-12-01&fim=2026-12-31", None, ()),
    ]


def test_sem_token_401(client, auth, base):
    plano = criar(client, auth, base, tecnico_responsavel_id=base["T001"])
    for metodo, caminho, corpo, _ in _rotas(base, plano["id"]):
        assert client.request(metodo, caminho, json=corpo).status_code == 401, (metodo, caminho)


def test_perfil_errado_403(client, auth, base):
    plano = criar(client, auth, base, tecnico_responsavel_id=base["T001"])
    for metodo, caminho, corpo, matriculas in _rotas(base, plano["id"]):
        for matricula in matriculas:
            r = client.request(metodo, caminho, json=corpo, headers=auth(matricula))
            assert r.status_code == 403, (metodo, caminho, matricula)
    atual = client.get(f"/preventivas/{plano['id']}", headers=auth("T001")).json()
    assert atual == plano  # nada mudou


@pytest.mark.parametrize("matricula", ["G001", "C001", "S001", "T001"])
def test_leitura_liberada_a_todos(client, auth, base, matricula):
    plano = criar(client, auth, base)
    assert client.get("/preventivas", headers=auth(matricula)).json()["total"] == 1
    assert client.get(f"/preventivas/{plano['id']}", headers=auth(matricula)).status_code == 200
    r = client.get("/preventivas/calendario", params={"inicio": "2027-01-01", "fim": "2027-01-31"}, headers=auth(matricula))
    assert r.status_code == 200 and len(r.json()["items"]) == 1


# ---------------------------------------------------------------------------
# Criação e alteração
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("matricula", ["G001", "C001"])
@pytest.mark.essenciais
def test_criar_preventiva_201(client, auth, base, matricula):
    corpo = criar(
        client, auth, base, quem=matricula, descricao_atividade="Drenar e higienizar",
        tecnico_responsavel_id=base["T001"],
    )
    assert corpo["status"] == "Agendada"
    assert corpo["codigo_pmp"] == "PMP-001"
    assert corpo["tecnico_responsavel_id"] == base["T001"]
    assert corpo["data_proxima_execucao"] == "2027-01-15"


def test_criar_preventiva_anual_permitida_rn016_em_aberto(client, auth, base):
    assert criar(client, auth, base, frequencia="Anual")["frequencia"] == "Anual"


def test_criar_preventiva_conflitos_e_referencias(client, auth, base):
    criar(client, auth, base)
    r = client.post("/preventivas", json=novo_plano(base), headers=auth("C001"))
    assert r.status_code == 409
    r = client.post("/preventivas", json=novo_plano(base, codigo_pmp="P2", reservatorio_id=999), headers=auth("C001"))
    assert r.status_code == 404
    r = client.post("/preventivas", json=novo_plano(base, codigo_pmp="P2", tecnico_responsavel_id=999), headers=auth("C001"))
    assert r.status_code == 404
    for nao_tecnico in (base["S001"], base["TI01"]):
        r = client.post(
            "/preventivas", json=novo_plano(base, codigo_pmp="P2", tecnico_responsavel_id=nao_tecnico), headers=auth("C001")
        )
        assert r.status_code == 422


@pytest.mark.parametrize(
    "extra",
    [
        {"frequencia": "Diária"},
        {"codigo_pmp": " "},
        {"codigo_pmp": "x" * 51},
        {"titulo_atividade": "x" * 101},
        {"data_proxima_execucao": "15/01/2027"},
        {"status": "Atrasada"},  # status não vem no corpo de criação
    ],
)
def test_criar_preventiva_invalida_422(client, auth, base, extra):
    assert client.post("/preventivas", json=novo_plano(base, **extra), headers=auth("G001")).status_code == 422


def test_atualizar_preventiva(client, auth, base):
    plano = criar(client, auth, base, tecnico_responsavel_id=base["T001"])
    r = client.patch(
        f"/preventivas/{plano['id']}",
        json={"frequencia": "Mensal", "reservatorio_id": base["tq2"], "tecnico_responsavel_id": None},
        headers=auth("G001"),
    )
    assert r.status_code == 200
    assert (r.json()["frequencia"], r.json()["reservatorio_id"], r.json()["tecnico_responsavel_id"]) == (
        "Mensal",
        base["tq2"],
        None,
    )


def test_atualizar_preventiva_erros(client, auth, base):
    plano = criar(client, auth, base)
    criar(client, auth, base, codigo_pmp="PMP-002")
    url = f"/preventivas/{plano['id']}"
    assert client.patch(url, json={"codigo_pmp": "PMP-002"}, headers=auth("C001")).status_code == 409
    assert client.patch(url, json={"codigo_pmp": "PMP-001"}, headers=auth("C001")).status_code == 200  # o próprio
    assert client.patch(url, json={"reservatorio_id": 999}, headers=auth("C001")).status_code == 404
    assert client.patch(url, json={"tecnico_responsavel_id": base["TI01"]}, headers=auth("C001")).status_code == 422
    assert client.patch(url, json={"status": "Atrasada"}, headers=auth("C001")).status_code == 422  # calculado
    assert client.patch(url, json={"frequencia": None}, headers=auth("C001")).status_code == 422
    assert client.patch(url, json={}, headers=auth("C001")).status_code == 422
    assert client.patch("/preventivas/999", json={"titulo_atividade": "x"}, headers=auth("C001")).status_code == 404


# ---------------------------------------------------------------------------
# Listagem, Atrasada calculada e concluir
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_atrasada_calculada_e_nao_gravada(client, auth, base, session_factory):
    atrasada = criar(client, auth, base, codigo_pmp="A", data_proxima_execucao="2026-12-06")
    em_dia = criar(client, auth, base, codigo_pmp="B", data_proxima_execucao="2026-12-07")
    assert atrasada["status"] == "Atrasada"
    assert em_dia["status"] == "Agendada"
    with session_factory() as s:
        assert s.get(PlanoManutencaoPreventiva, atrasada["id"]).status == "Agendada"

    def ids(**params):
        r = client.get("/preventivas", params=params, headers=auth("T001"))
        assert r.status_code == 200, r.text
        return [p["id"] for p in r.json()["items"]]

    assert ids(status="Atrasada") == [atrasada["id"]]
    assert ids(status="Agendada") == [em_dia["id"]]

    # Um dia depois, a que vencia hoje também atrasa (relógio injetável).
    app.dependency_overrides[hoje] = lambda: date(2026, 12, 8)
    assert ids(status="Atrasada") == [atrasada["id"], em_dia["id"]]


def test_listar_preventivas_paginacao_e_filtros(client, auth, base):
    a = criar(client, auth, base, codigo_pmp="A", frequencia="Mensal", data_proxima_execucao="2027-03-01")
    b = criar(
        client, auth, base, codigo_pmp="B", reservatorio_id=base["tq2"], tecnico_responsavel_id=base["T002"],
        data_proxima_execucao="2027-01-01",
    )
    c = criar(client, auth, base, codigo_pmp="C", frequencia="Mensal", data_proxima_execucao="2027-02-01")
    client.patch(f"/preventivas/{c['id']}", json={"status": "Em Execução"}, headers=auth("G001"))

    def ids(**params):
        r = client.get("/preventivas", params=params, headers=auth("G001"))
        assert r.status_code == 200, r.text
        return [p["id"] for p in r.json()["items"]]

    assert ids() == [b["id"], c["id"], a["id"]]  # por data da próxima execução
    pagina = client.get("/preventivas", params={"page": 2, "page_size": 2}, headers=auth("G001")).json()
    assert (pagina["total"], [p["id"] for p in pagina["items"]]) == (3, [a["id"]])
    assert ids(frequencia="Mensal") == [c["id"], a["id"]]
    assert ids(reservatorio_id=base["tq2"]) == [b["id"]]
    assert ids(tecnico_responsavel_id=base["T002"]) == [b["id"]]
    assert ids(status="Em Execução") == [c["id"]]
    assert ids(status="Agendada", frequencia="Mensal") == [a["id"]]
    for invalido in ({"status": "Cancelada"}, {"frequencia": "Diária"}, {"page_size": 0}):
        assert client.get("/preventivas", params=invalido, headers=auth("G001")).status_code == 422


@pytest.mark.parametrize("matricula", ["G001", "C001", "T001"])
@pytest.mark.essenciais
def test_concluir_avanca_a_data(client, auth, base, matricula):
    plano = criar(
        client, auth, base, frequencia="Mensal", data_proxima_execucao="2026-11-30",
        tecnico_responsavel_id=base["T001"],
    )
    assert plano["status"] == "Atrasada"
    r = client.post(f"/preventivas/{plano['id']}/concluir", headers=auth(matricula))
    assert r.status_code == 200, r.text
    assert (r.json()["data_proxima_execucao"], r.json()["status"]) == ("2026-12-30", "Agendada")
    r = client.post(f"/preventivas/{plano['id']}/concluir", headers=auth(matricula))
    assert r.json()["data_proxima_execucao"] == "2027-01-30"


def test_concluir_em_execucao_volta_a_agendada(client, auth, base):
    plano = criar(client, auth, base, frequencia="Anual", data_proxima_execucao="2028-02-29")
    client.patch(f"/preventivas/{plano['id']}", json={"status": "Em Execução"}, headers=auth("C001"))
    r = client.post(f"/preventivas/{plano['id']}/concluir", headers=auth("C001"))
    assert (r.json()["data_proxima_execucao"], r.json()["status"]) == ("2029-02-28", "Agendada")


def test_concluir_encerrada_409_e_inexistente_404(client, auth, base):
    plano = criar(client, auth, base)
    client.patch(f"/preventivas/{plano['id']}", json={"status": "Concluída"}, headers=auth("G001"))
    assert client.post(f"/preventivas/{plano['id']}/concluir", headers=auth("G001")).status_code == 409
    assert client.post("/preventivas/999/concluir", headers=auth("G001")).status_code == 404


# ---------------------------------------------------------------------------
# Calendário
# ---------------------------------------------------------------------------
def _calendario(client, auth, inicio, fim, quem="T001"):
    return client.get("/preventivas/calendario", params={"inicio": inicio, "fim": fim}, headers=auth(quem))


@pytest.mark.parametrize(
    "inicio, fim",
    [
        ("2026-12-31", "2026-12-01"),  # fim < inicio
        ("2026-01-01", "2027-01-02"),  # 367 dias
        ("2026-01-01", "2028-01-01"),
        ("2026-13-01", "2026-12-31"),
        ("01/12/2026", "2026-12-31"),
    ],
)
def test_calendario_janela_invalida_422(client, auth, base, inicio, fim):
    assert _calendario(client, auth, inicio, fim).status_code == 422


def test_calendario_parametros_obrigatorios_422(client, auth, base):
    assert client.get("/preventivas/calendario", params={"inicio": "2026-12-01"}, headers=auth("T001")).status_code == 422
    assert client.get("/preventivas/calendario", headers=auth("T001")).status_code == 422


def test_calendario_janela_maxima_de_366_dias(client, auth, base):
    assert _calendario(client, auth, "2028-01-01", "2028-12-31").status_code == 200  # ano bissexto inteiro
    assert _calendario(client, auth, "2026-12-07", "2026-12-07").status_code == 200  # um dia


@pytest.mark.essenciais
def test_calendario_expande_e_ordena(client, auth, base):
    semanal = criar(
        client, auth, base, codigo_pmp="SEM", frequencia="Semanal", data_proxima_execucao="2026-12-01",
        tecnico_responsavel_id=base["T001"],
    )
    mensal = criar(client, auth, base, codigo_pmp="MEN", frequencia="Mensal", data_proxima_execucao="2026-10-31")
    criar(client, auth, base, codigo_pmp="FUT", frequencia="Anual", data_proxima_execucao="2027-06-01")
    encerrada = criar(client, auth, base, codigo_pmp="ENC", frequencia="Semanal", data_proxima_execucao="2026-12-02")
    client.patch(f"/preventivas/{encerrada['id']}", json={"status": "Concluída"}, headers=auth("G001"))

    r = _calendario(client, auth, "2026-12-01", "2027-01-31")
    assert r.status_code == 200
    corpo = r.json()
    assert (corpo["inicio"], corpo["fim"]) == ("2026-12-01", "2027-01-31")
    linhas = [(o["data"], o["codigo_pmp"], o["atrasada"]) for o in corpo["items"]]
    assert linhas == [
        ("2026-12-01", "SEM", True),  # ocorrência pendente, já vencida
        ("2026-12-08", "SEM", False),
        ("2026-12-15", "SEM", False),
        ("2026-12-22", "SEM", False),
        ("2026-12-29", "SEM", False),
        # Mensal com base em 31/10: a de 30/11 fica antes da janela; 31/12 e 31/01 dentro.
        ("2026-12-31", "MEN", False),
        ("2027-01-05", "SEM", False),
        ("2027-01-12", "SEM", False),
        ("2027-01-19", "SEM", False),
        ("2027-01-26", "SEM", False),
        ("2027-01-31", "MEN", False),
    ]
    primeiro = corpo["items"][0]
    assert primeiro["preventiva_id"] == semanal["id"]
    assert primeiro["status_plano"] == "Atrasada"
    assert primeiro["tecnico_responsavel_id"] == base["T001"]
    assert primeiro["reservatorio_id"] == base["tq1"]
    assert {o["preventiva_id"] for o in corpo["items"]} == {semanal["id"], mensal["id"]}


def test_calendario_fim_de_mes_e_bissexto(client, auth, base):
    criar(client, auth, base, codigo_pmp="M", frequencia="Mensal", data_proxima_execucao="2028-01-31")
    criar(client, auth, base, codigo_pmp="S", frequencia="Semestral", data_proxima_execucao="2027-08-31")
    datas = [(o["data"], o["codigo_pmp"]) for o in _calendario(client, auth, "2028-01-01", "2028-04-30").json()["items"]]
    assert datas == [("2028-01-31", "M"), ("2028-02-29", "M"), ("2028-02-29", "S"), ("2028-03-31", "M"), ("2028-04-30", "M")]


# ---------------------------------------------------------------------------
# Auditoria
# ---------------------------------------------------------------------------
@pytest.fixture
def audit_log(caplog):
    logger = logging.getLogger("thaf.auditoria")
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


def test_auditoria_preventiva(client, auth, base, audit_log):
    plano = criar(client, auth, base, tecnico_responsavel_id=base["T001"])
    client.patch(f"/preventivas/{plano['id']}", json={"titulo_atividade": "Inspeção"}, headers=auth("G001"))
    client.post(f"/preventivas/{plano['id']}/concluir", headers=auth("T001"))
    client.post(f"/preventivas/{plano['id']}/concluir", headers=auth("T002"))
    client.post("/preventivas", json=novo_plano(base), headers=auth("C001"))
    eventos = [json.loads(r.getMessage()) for r in audit_log.records if r.name == "thaf.auditoria"]
    assert [(e["acao"], e["alvo_id"], e["resultado"], e["autor_id"]) for e in eventos] == [
        ("preventiva.criar", plano["id"], "sucesso", base["C001"]),
        ("preventiva.atualizar", plano["id"], "sucesso", base["G001"]),
        ("preventiva.concluir", plano["id"], "sucesso", base["T001"]),
        ("preventiva.concluir", plano["id"], "proibido", base["T002"]),
        ("preventiva.criar", None, "conflito", base["C001"]),
    ]
    assert eventos[1]["campos"] == ["titulo_atividade"]
    assert all(e["ip"] for e in eventos)
    assert "senha" not in " ".join(r.getMessage() for r in audit_log.records)
