"""Confere que os modelos de setores_planta, reservatorios e leituras_telemetria espelham
docs/schema-mysql.sql (tipos, nulabilidade, defaults, UNIQUE e FKs). O trigger do MySQL
não existe no SQLite e não é testado aqui."""

import pytest
from sqlalchemy import TIMESTAMP, BigInteger, Enum, Integer, Numeric, String, Text
from sqlalchemy.dialects import mysql

from app.models import LeituraTelemetria, Reservatorio, SetorPlanta

# tabela -> {coluna: (tipo, nullable, server_default ou None)}
ESPERADO = {
    SetorPlanta: {
        "id_setor": (Integer, False, None),
        "nome_setor": (String(100), False, None),
        "descricao_setor": (Text, True, None),
    },
    Reservatorio: {
        "id_reservatorio": (Integer, False, None),
        "setor_id": (Integer, False, None),
        "tag_ativo": (String(20), False, None),
        "nome_reservatorio": (String(100), False, None),
        "capacidade_maxima_litros": (Numeric(10, 2), False, "8500.00"),
        "nivel_alerta_minimo_pct": (Integer, False, "30"),
        "nivel_alerta_maximo_pct": (Integer, False, "90"),
        "status_operacional": (Enum, True, "Operando"),
        "ultima_atualizacao": (TIMESTAMP, True, "CURRENT_TIMESTAMP"),
    },
    LeituraTelemetria: {
        "id_leitura": (BigInteger, False, None),
        "reservatorio_id": (Integer, False, None),
        "nivel_percentual": (Integer, False, None),
        "corrente": (Numeric(6, 2), False, None),
        "vibracao": (Numeric(6, 2), False, None),
        "rotacao": (Integer, False, None),
        "temperatura": (Numeric(5, 2), False, None),
        "estado": (Integer, False, None),
        "pressao": (Numeric(6, 2), False, None),
        "vazao": (Numeric(10, 2), False, None),
        "registrado_em": (TIMESTAMP, True, "CURRENT_TIMESTAMP"),
    },
}


@pytest.mark.parametrize("modelo", list(ESPERADO), ids=lambda m: m.__tablename__)
def test_colunas_espelham_schema(modelo):
    tabela = modelo.__table__
    assert list(tabela.columns.keys()) == list(ESPERADO[modelo])
    for nome, (tipo, nullable, default) in ESPERADO[modelo].items():
        coluna = tabela.columns[nome]
        # Tipo como o MySQL o veria (o BIGINT tem variante INTEGER só para o SQLite).
        real = coluna.type.dialect_impl(mysql.dialect())
        assert isinstance(real, type(tipo) if not isinstance(tipo, type) else tipo), nome
        for attr in ("length", "precision", "scale"):
            if not isinstance(tipo, type) and getattr(tipo, attr, None) is not None:
                assert getattr(real, attr) == getattr(tipo, attr), (nome, attr)
        assert coluna.nullable is nullable, nome
        if default is None:
            assert coluna.server_default is None, nome
        else:
            assert str(coluna.server_default.arg).upper() == default.upper(), nome


def test_enum_status_operacional():
    assert tuple(Reservatorio.__table__.c.status_operacional.type.enums) == (
        "Operando",
        "Em Manutenção",
        "Crítico",
        "Parado",
    )


def test_unique_e_fks():
    assert SetorPlanta.__table__.c.nome_setor.unique
    assert Reservatorio.__table__.c.tag_ativo.unique
    (fk_setor,) = Reservatorio.__table__.c.setor_id.foreign_keys
    assert (fk_setor.target_fullname, fk_setor.ondelete, fk_setor.onupdate) == (
        "setores_planta.id_setor",
        "RESTRICT",
        "CASCADE",
    )
    (fk_res,) = LeituraTelemetria.__table__.c.reservatorio_id.foreign_keys
    assert (fk_res.target_fullname, fk_res.ondelete) == ("reservatorios.id_reservatorio", "CASCADE")
