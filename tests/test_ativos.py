"""Setores, reservatórios (RF01) e situação atual (RF03). SQLite em memória (ver conftest).

As leituras de telemetria são inseridas DIRETO no banco de teste, só para simular a
ingestão do Egon (T05): a API não grava telemetria. O trigger de alarmes do MySQL não
existe no SQLite, e nenhum teste depende dele."""

import json
import logging
from datetime import datetime
from decimal import Decimal

import pytest

from app.models import LeituraTelemetria, Reservatorio, SetorPlanta


@pytest.fixture
def ativos(session_factory):
    """Setor 'Utilidades' com o reservatório TQ-01 (sem leitura) e TQ-02 (com 2 leituras)."""
    with session_factory() as s:
        setor = SetorPlanta(nome_setor="Utilidades", descricao_setor="Água industrial")
        s.add(setor)
        s.flush()
        tq1 = Reservatorio(setor_id=setor.id_setor, tag_ativo="TQ-01", nome_reservatorio="Tanque 1")
        tq2 = Reservatorio(setor_id=setor.id_setor, tag_ativo="TQ-02", nome_reservatorio="Tanque 2")
        s.add_all([tq1, tq2])
        s.flush()
        leitura = dict(
            reservatorio_id=tq2.id_reservatorio,
            corrente=Decimal("3.75"),
            vibracao=Decimal("1.45"),
            rotacao=3480,
            temperatura=Decimal("52.50"),
            pressao=Decimal("1.20"),
        )
        s.add_all(
            [
                LeituraTelemetria(
                    **leitura, nivel_percentual=40, estado=3, vazao=Decimal("100.00"),
                    registrado_em=datetime(2026, 12, 1, 10, 0, 0),
                ),
                LeituraTelemetria(
                    **leitura, nivel_percentual=72, estado=7, vazao=Decimal("350.50"),
                    registrado_em=datetime(2026, 12, 1, 10, 5, 0),
                ),
            ]
        )
        s.commit()
        return {"setor": setor.id_setor, "tq1": tq1.id_reservatorio, "tq2": tq2.id_reservatorio}


def _novo_reservatorio(setor_id: int, **extra) -> dict:
    corpo = {"setor_id": setor_id, "tag_ativo": "TQ-10", "nome_reservatorio": "Tanque 10"}
    corpo.update(extra)
    return corpo


# ---------------------------------------------------------------------------
# 401 sem token (todas as rotas) e 403 com perfil errado (rotas de escrita)
# ---------------------------------------------------------------------------
def _rotas(ids):
    return [
        # (método, caminho, corpo, matrícula SEM permissão; None = leitura liberada a todos)
        ("POST", "/setores", {"nome_setor": "Novo"}, "S001"),
        ("GET", "/setores", None, None),
        ("GET", f"/setores/{ids['setor']}", None, None),
        ("PATCH", f"/setores/{ids['setor']}", {"descricao_setor": "x"}, "T001"),
        ("POST", "/reservatorios", _novo_reservatorio(ids["setor"]), "T001"),
        ("GET", "/reservatorios", None, None),
        ("GET", f"/reservatorios/{ids['tq1']}", None, None),
        ("PATCH", f"/reservatorios/{ids['tq1']}", {"nome_reservatorio": "x"}, "S001"),
        ("GET", f"/reservatorios/{ids['tq2']}/situacao-atual", None, None),
    ]


def test_sem_token_401(client, ativos):
    for metodo, caminho, corpo, _ in _rotas(ativos):
        r = client.request(metodo, caminho, json=corpo)
        assert r.status_code == 401, (metodo, caminho)


def test_escrita_perfil_errado_403(client, auth, ativos):
    for metodo, caminho, corpo, matricula in _rotas(ativos):
        if matricula is None:
            continue
        r = client.request(metodo, caminho, json=corpo, headers=auth(matricula))
        assert r.status_code == 403, (metodo, caminho)


def test_leitura_liberada_para_qualquer_perfil(client, auth, ativos):
    # Rotas de leitura não têm "perfil errado": o Técnico (menor acesso) também lê.
    for metodo, caminho, corpo, matricula in _rotas(ativos):
        if matricula is not None:
            continue
        for quem in ("T001", "S001"):
            r = client.request(metodo, caminho, json=corpo, headers=auth(quem))
            assert r.status_code == 200, (metodo, caminho, quem)


# ---------------------------------------------------------------------------
# Setores
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("matricula", ["G001", "C001"])
@pytest.mark.essenciais
def test_criar_setor_201(client, auth, matricula):
    r = client.post("/setores", json={"nome_setor": " Tratamento "}, headers=auth(matricula))
    assert r.status_code == 201
    assert r.json() == {"id": r.json()["id"], "nome_setor": "Tratamento", "descricao_setor": None}


@pytest.mark.essenciais
def test_setor_duplicado_409(client, auth, ativos):
    h = auth("G001")
    assert client.post("/setores", json={"nome_setor": "Utilidades"}, headers=h).status_code == 409
    outro = client.post("/setores", json={"nome_setor": "Outro"}, headers=h).json()["id"]
    assert client.patch(f"/setores/{outro}", json={"nome_setor": "Utilidades"}, headers=h).status_code == 409


@pytest.mark.essenciais
def test_listar_obter_atualizar_setor(client, auth, ativos):
    lista = client.get("/setores", headers=auth("T001")).json()
    assert (lista["total"], lista["items"][0]["nome_setor"]) == (1, "Utilidades")
    assert client.get(f"/setores/{ativos['setor']}", headers=auth("T001")).json()["nome_setor"] == "Utilidades"
    assert client.get("/setores/999", headers=auth("T001")).status_code == 404

    r = client.patch(f"/setores/{ativos['setor']}", json={"descricao_setor": None}, headers=auth("C001"))
    assert r.status_code == 200
    assert r.json()["descricao_setor"] is None
    assert client.patch("/setores/999", json={"nome_setor": "X"}, headers=auth("C001")).status_code == 404


@pytest.mark.parametrize("corpo", [{}, {"nome_setor": ""}, {"nome_setor": None}, {"nome_setor": "x" * 101}])
def test_setor_invalido_422(client, auth, ativos, corpo):
    assert client.patch(f"/setores/{ativos['setor']}", json=corpo, headers=auth("G001")).status_code == 422


# ---------------------------------------------------------------------------
# Reservatórios (RF01)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("matricula", ["G001", "C001"])
def test_criar_reservatorio_201_com_defaults(client, auth, ativos, matricula):
    r = client.post("/reservatorios", json=_novo_reservatorio(ativos["setor"]), headers=auth(matricula))
    assert r.status_code == 201
    body = r.json()
    assert body["tag_ativo"] == "TQ-10"
    assert body["capacidade_maxima_litros"] == 8500.0  # número no JSON, default do schema
    assert (body["nivel_alerta_minimo_pct"], body["nivel_alerta_maximo_pct"]) == (30, 90)
    assert body["status_operacional"] == "Operando"
    assert body["ultima_atualizacao"] is not None


@pytest.mark.essenciais
def test_criar_reservatorio_completo(client, auth, ativos):
    corpo = _novo_reservatorio(
        ativos["setor"],
        capacidade_maxima_litros=12000.5,
        nivel_alerta_minimo_pct=0,
        nivel_alerta_maximo_pct=100,
        status_operacional="Em Manutenção",
    )
    r = client.post("/reservatorios", json=corpo, headers=auth("G001"))
    assert r.status_code == 201
    assert r.json()["capacidade_maxima_litros"] == 12000.5
    assert r.json()["status_operacional"] == "Em Manutenção"


def test_tag_duplicada_409(client, auth, ativos):
    h = auth("G001")
    r = client.post("/reservatorios", json=_novo_reservatorio(ativos["setor"], tag_ativo="TQ-01"), headers=h)
    assert r.status_code == 409
    r = client.patch(f"/reservatorios/{ativos['tq2']}", json={"tag_ativo": "TQ-01"}, headers=h)
    assert r.status_code == 409
    # Reenviar a própria tag não é conflito.
    r = client.patch(f"/reservatorios/{ativos['tq1']}", json={"tag_ativo": "TQ-01"}, headers=h)
    assert r.status_code == 200


def test_setor_inexistente_404(client, auth, ativos):
    h = auth("G001")
    assert client.post("/reservatorios", json=_novo_reservatorio(999), headers=h).status_code == 404
    r = client.patch(f"/reservatorios/{ativos['tq1']}", json={"setor_id": 999}, headers=h)
    assert r.status_code == 404
    assert r.json() == {"detail": "Setor não encontrado."}


@pytest.mark.parametrize(
    "alteracao",
    [
        {"capacidade_maxima_litros": 0},
        {"capacidade_maxima_litros": -10},
        {"capacidade_maxima_litros": 1.234},  # DECIMAL(10,2)
        {"capacidade_maxima_litros": 123456789.0},  # acima de DECIMAL(10,2)
        {"nivel_alerta_minimo_pct": -1},
        {"nivel_alerta_maximo_pct": 101},
        {"nivel_alerta_minimo_pct": 50, "nivel_alerta_maximo_pct": 50},
        {"nivel_alerta_minimo_pct": 80, "nivel_alerta_maximo_pct": 20},
        {"status_operacional": "Desligado"},
        {"tag_ativo": ""},
        {"tag_ativo": "X" * 21},
        {"id_reservatorio": 5},  # campo extra
    ],
)
def test_criar_reservatorio_invalido_422(client, auth, ativos, alteracao):
    r = client.post("/reservatorios", json=_novo_reservatorio(ativos["setor"], **alteracao), headers=auth("G001"))
    assert r.status_code == 422


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"nome_reservatorio": None},
        {"capacidade_maxima_litros": 0},
        # Combina com o valor gravado (máximo 90): mínimo 90 não é menor que o máximo.
        {"nivel_alerta_minimo_pct": 90},
        # Combina com o valor gravado (mínimo 30).
        {"nivel_alerta_maximo_pct": 30},
    ],
)
def test_atualizar_reservatorio_invalido_422(client, auth, ativos, corpo):
    r = client.patch(f"/reservatorios/{ativos['tq1']}", json=corpo, headers=auth("C001"))
    assert r.status_code == 422


@pytest.mark.essenciais
def test_atualizar_reservatorio_200(client, auth, ativos):
    r = client.patch(
        f"/reservatorios/{ativos['tq1']}",
        json={"nome_reservatorio": "Tanque Principal", "nivel_alerta_minimo_pct": 20, "capacidade_maxima_litros": 9000},
        headers=auth("C001"),
    )
    assert r.status_code == 200
    body = r.json()
    assert (body["nome_reservatorio"], body["nivel_alerta_minimo_pct"], body["capacidade_maxima_litros"]) == (
        "Tanque Principal",
        20,
        9000.0,
    )
    assert client.patch("/reservatorios/999", json={"nome_reservatorio": "X"}, headers=auth("C001")).status_code == 404


def test_inativacao_provisoria_status_parado(client, auth, ativos):
    r = client.patch(f"/reservatorios/{ativos['tq1']}", json={"status_operacional": "Parado"}, headers=auth("G001"))
    assert r.status_code == 200
    assert r.json()["status_operacional"] == "Parado"
    parados = client.get("/reservatorios", params={"status_operacional": "Parado"}, headers=auth("T001")).json()
    assert [x["tag_ativo"] for x in parados["items"]] == ["TQ-01"]
    # Continua consultável (sem DELETE físico).
    assert client.get(f"/reservatorios/{ativos['tq1']}", headers=auth("T001")).status_code == 200


def test_auditoria_de_ativos(client, auth, ativos, caplog):
    logger = logging.getLogger("thaf.auditoria")  # não propaga para o root
    logger.addHandler(caplog.handler)
    try:
        client.patch(f"/reservatorios/{ativos['tq1']}", json={"status_operacional": "Parado"}, headers=auth("C001"))
        client.post("/reservatorios", json=_novo_reservatorio(ativos["setor"], tag_ativo="TQ-01"), headers=auth("C001"))
        client.post("/setores", json={"nome_setor": "Bombeamento"}, headers=auth("G001"))
    finally:
        logger.removeHandler(caplog.handler)
    eventos = [json.loads(r.getMessage()) for r in caplog.records if r.name == "thaf.auditoria"]
    assert [(e["acao"], e["alvo"], e["resultado"]) for e in eventos] == [
        ("reservatorio.inativar", "reservatorio", "sucesso"),
        ("reservatorio.criar", "reservatorio", "conflito"),
        ("setor.criar", "setor", "sucesso"),
    ]
    assert eventos[0]["alvo_id"] == ativos["tq1"]
    assert eventos[0]["campos"] == ["status_operacional"]
    assert all(e["ip"] == "testclient" and e["autor_id"] for e in eventos)


@pytest.mark.essenciais
def test_listar_e_obter_reservatorios(client, auth, ativos):
    h = auth("T001")
    body = client.get("/reservatorios", params={"page_size": 1}, headers=h).json()
    assert (body["total"], len(body["items"]), body["items"][0]["tag_ativo"]) == (2, 1, "TQ-01")
    filtrado = client.get("/reservatorios", params={"tag_ativo": "TQ-02"}, headers=h).json()
    assert [x["id"] for x in filtrado["items"]] == [ativos["tq2"]]
    por_setor = client.get("/reservatorios", params={"setor_id": 999}, headers=h).json()
    assert por_setor["total"] == 0
    assert client.get("/reservatorios/999", headers=h).status_code == 404
    assert client.get("/reservatorios", params={"status_operacional": "X"}, headers=h).status_code == 422


def test_nao_existe_delete_de_ativos(client, auth, ativos):
    h = auth("G001")
    assert client.delete(f"/reservatorios/{ativos['tq1']}", headers=h).status_code == 405
    assert client.delete(f"/setores/{ativos['setor']}", headers=h).status_code == 405


# ---------------------------------------------------------------------------
# RF03: situação atual (somente leitura)
# ---------------------------------------------------------------------------
@pytest.mark.essenciais
def test_situacao_atual_ultima_leitura(client, auth, ativos):
    r = client.get(f"/reservatorios/{ativos['tq2']}/situacao-atual", headers=auth("T001"))
    assert r.status_code == 200
    assert r.json() == {
        "reservatorio_id": ativos["tq2"],
        "tag_ativo": "TQ-02",
        "nome_reservatorio": "Tanque 2",
        "status_operacional": "Operando",
        "leitura": {
            "nivel_percentual": 72,
            "vazao": 350.5,
            "estado": 7,
            "registrado_em": "2026-12-01T10:05:00",
        },
    }


def test_situacao_atual_sem_leitura_null(client, auth, ativos):
    r = client.get(f"/reservatorios/{ativos['tq1']}/situacao-atual", headers=auth("S001"))
    assert r.status_code == 200
    assert r.json()["leitura"] is None
    assert r.json()["status_operacional"] == "Operando"


def test_situacao_atual_404(client, auth):
    assert client.get("/reservatorios/999/situacao-atual", headers=auth("T001")).status_code == 404


def test_situacao_atual_nao_grava_nada(client, auth, ativos, session_factory):
    from sqlalchemy import func, select

    with session_factory() as s:
        antes = s.scalar(select(func.count()).select_from(LeituraTelemetria))
    client.get(f"/reservatorios/{ativos['tq2']}/situacao-atual", headers=auth("T001"))
    with session_factory() as s:
        assert s.scalar(select(func.count()).select_from(LeituraTelemetria)) == antes
