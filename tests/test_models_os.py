"""Confere que os modelos de solicitacoes_servico, ordens_servico e plano_manutencao_preventiva
espelham docs/schema-mysql.sql (tipos, nulabilidade, defaults, ENUMs, UNIQUE e FKs com ON DELETE)."""

import pytest
from sqlalchemy import TIMESTAMP, Date, Enum, Integer, String, Text, Time
from sqlalchemy.dialects import mysql

from app.models import OrdemServico, PlanoManutencaoPreventiva, SolicitacaoServico

# tabela -> {coluna: (tipo, nullable, server_default ou None)}
ESPERADO = {
    SolicitacaoServico: {
        "id_ss": (Integer, False, None),
        "reservatorio_id": (Integer, False, None),
        "solicitante_id": (Integer, False, None),
        "tecnico_responsavel_id": (Integer, True, None),
        "aprovador_id": (Integer, True, None),
        "descricao_problema": (Text, False, None),
        "prioridade": (Enum, True, "Média"),
        "tipo_manutencao": (Enum, True, "Corretiva"),
        "status": (Enum, True, "Aberta"),
        "criado_em": (TIMESTAMP, True, "CURRENT_TIMESTAMP"),
        "atualizado_em": (TIMESTAMP, True, "CURRENT_TIMESTAMP"),
    },
    OrdemServico: {
        "id_os": (Integer, False, None),
        "solicitacao_id": (Integer, False, None),
        "reservatorio_id": (Integer, False, None),
        "tecnico_executor_id": (Integer, False, None),
        "tipo_manutencao": (Enum, False, None),
        "descricao_execucao": (Text, False, None),
        "pecas_utilizadas": (Text, True, None),
        "data_execucao": (Date, False, None),
        "hora_inicio": (Time, False, None),
        "hora_fim": (Time, False, None),
        "criado_em": (TIMESTAMP, True, "CURRENT_TIMESTAMP"),
    },
    PlanoManutencaoPreventiva: {
        "id_pmp": (Integer, False, None),
        "reservatorio_id": (Integer, False, None),
        "tecnico_responsavel_id": (Integer, True, None),
        "codigo_pmp": (String(50), False, None),
        "titulo_atividade": (String(100), False, None),
        "descricao_atividade": (Text, True, None),
        "frequencia": (Enum, False, None),
        "data_proxima_execucao": (Date, False, None),
        "status": (Enum, True, "Agendada"),
    },
}


@pytest.mark.parametrize("modelo", list(ESPERADO), ids=lambda m: m.__tablename__)
def test_colunas_espelham_schema(modelo):
    tabela = modelo.__table__
    assert list(tabela.columns.keys()) == list(ESPERADO[modelo])
    for nome, (tipo, nullable, default) in ESPERADO[modelo].items():
        coluna = tabela.columns[nome]
        real = coluna.type.dialect_impl(mysql.dialect())
        assert isinstance(real, type(tipo) if not isinstance(tipo, type) else tipo), nome
        if not isinstance(tipo, type) and getattr(tipo, "length", None) is not None:
            assert real.length == tipo.length, nome
        assert coluna.nullable is nullable, nome
        if default is None:
            assert coluna.server_default is None, nome
        else:
            assert str(coluna.server_default.arg).upper() == default.upper(), nome


@pytest.mark.parametrize(
    "coluna, valores",
    [
        (SolicitacaoServico.__table__.c.prioridade, ("Baixa", "Média", "Alta", "Crítica")),
        (SolicitacaoServico.__table__.c.tipo_manutencao, ("Corretiva", "Preventiva", "Preditiva")),
        (
            SolicitacaoServico.__table__.c.status,
            ("Aberta", "Em Análise", "Aguardando Peças", "Em Execução", "Aguardando Validação", "Concluída"),
        ),
        (OrdemServico.__table__.c.tipo_manutencao, ("Corretiva", "Preventiva", "Preditiva", "Melhoria")),
        (
            PlanoManutencaoPreventiva.__table__.c.frequencia,
            ("Semanal", "Quinzenal", "Mensal", "Semestral", "Anual"),
        ),
        (PlanoManutencaoPreventiva.__table__.c.status, ("Agendada", "Em Execução", "Concluída", "Atrasada")),
    ],
    ids=lambda v: v.name if hasattr(v, "name") else None,
)
def test_enums(coluna, valores):
    assert tuple(coluna.type.enums) == valores


def _fk(coluna):
    (fk,) = coluna.foreign_keys
    return fk.target_fullname, fk.ondelete


def test_fks_e_on_delete():
    ss = SolicitacaoServico.__table__.c
    assert _fk(ss.reservatorio_id) == ("reservatorios.id_reservatorio", "CASCADE")
    assert _fk(ss.solicitante_id) == ("usuarios.id_usuario", "CASCADE")
    assert _fk(ss.tecnico_responsavel_id) == ("usuarios.id_usuario", "SET NULL")
    assert _fk(ss.aprovador_id) == ("usuarios.id_usuario", "SET NULL")

    os_ = OrdemServico.__table__.c
    assert _fk(os_.solicitacao_id) == ("solicitacoes_servico.id_ss", "CASCADE")
    assert _fk(os_.reservatorio_id) == ("reservatorios.id_reservatorio", "CASCADE")
    assert _fk(os_.tecnico_executor_id) == ("usuarios.id_usuario", "RESTRICT")

    pmp = PlanoManutencaoPreventiva.__table__.c
    assert _fk(pmp.reservatorio_id) == ("reservatorios.id_reservatorio", "CASCADE")
    assert _fk(pmp.tecnico_responsavel_id) == ("usuarios.id_usuario", "SET NULL")
    assert pmp.codigo_pmp.unique
