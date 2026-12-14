"""Apoio dos testes de segurança (T04-S3-A): inventário real das rotas, matriz de perfis
esperada, corpos válidos e um cenário pequeno. SQLite em memória (ver conftest).

A MATRIZ é escrita à mão de propósito: se ela fosse lida das dependências das rotas, tirar
o require_perfis de uma rota mudaria a expectativa junto e nenhum teste falharia."""

import json
import logging
import re

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy import select

from app.main import app
from app.models import Perfil, PerfilNome, Reservatorio, SetorPlanta, Usuario

# Perfil -> matrícula semeada no conftest.
PERFIS = {"Gerente": "G001", "Coordenador": "C001", "Supervisor": "S001", "Técnico": "T001"}
TODOS = frozenset(PERFIS)
GC = frozenset({"Gerente", "Coordenador"})
GCS = frozenset({"Gerente", "Coordenador", "Supervisor"})

ROTAS_PUBLICAS = frozenset({("GET", "/health"), ("POST", "/auth/login")})
ROTAS_DOCS = frozenset({"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"})
METODOS_ESCRITA = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Rota protegida -> perfis que passam no RBAC. "TODOS" com regra por objeto (só o técnico
# responsável) está marcado em REGRA_POR_OBJETO e é testado à parte.
MATRIZ = {
    ("GET", "/exemplo/restrito"): GC,
    ("POST", "/usuarios"): frozenset({"Gerente"}),
    ("GET", "/usuarios"): frozenset({"Gerente"}),
    ("GET", "/usuarios/{id_usuario}"): frozenset({"Gerente"}),
    ("PATCH", "/usuarios/{id_usuario}"): frozenset({"Gerente"}),
    ("GET", "/tecnicos"): GCS,
    ("POST", "/setores"): GC,
    ("GET", "/setores"): TODOS,
    ("GET", "/setores/{id_setor}"): TODOS,
    ("PATCH", "/setores/{id_setor}"): GC,
    ("POST", "/reservatorios"): GC,
    ("GET", "/reservatorios"): TODOS,
    ("GET", "/reservatorios/{id_reservatorio}"): TODOS,
    ("PATCH", "/reservatorios/{id_reservatorio}"): GC,
    ("GET", "/reservatorios/{id_reservatorio}/situacao-atual"): TODOS,
    ("GET", "/perfis"): TODOS,
    ("POST", "/solicitacoes-servico"): GCS,
    ("GET", "/solicitacoes-servico"): TODOS,
    ("GET", "/solicitacoes-servico/{id_ss}"): TODOS,
    ("PATCH", "/solicitacoes-servico/{id_ss}"): GCS,
    ("POST", "/solicitacoes-servico/{id_ss}/atribuir"): GCS,
    ("POST", "/solicitacoes-servico/{id_ss}/iniciar"): TODOS,
    ("POST", "/solicitacoes-servico/{id_ss}/ordens-servico"): TODOS,
    ("POST", "/solicitacoes-servico/{id_ss}/validar"): frozenset({"Supervisor", "Coordenador"}),
    ("GET", "/ordens-servico"): TODOS,
    ("GET", "/ordens-servico/{id_os}"): TODOS,
    ("POST", "/preventivas"): GC,
    ("GET", "/preventivas"): TODOS,
    ("GET", "/preventivas/calendario"): TODOS,
    ("GET", "/preventivas/{id_pmp}"): TODOS,
    ("PATCH", "/preventivas/{id_pmp}"): GC,
    ("POST", "/preventivas/{id_pmp}/concluir"): TODOS,
}
REGRA_POR_OBJETO = frozenset(
    {
        ("POST", "/solicitacoes-servico/{id_ss}/iniciar"),
        ("POST", "/solicitacoes-servico/{id_ss}/ordens-servico"),
        ("POST", "/preventivas/{id_pmp}/concluir"),
    }
)

OS_VALIDA = {
    "tipo_manutencao": "Corretiva",
    "descricao_execucao": "Troca do selo mecânico da bomba",
    "pecas_utilizadas": "1 selo mecânico",
    "data_execucao": "2026-12-05",
    "hora_inicio": "08:00",
    "hora_fim": "10:30",
}


def rotas_api() -> list[tuple[str, str]]:
    """(método, caminho) de TODAS as rotas da API, lidas de app.routes. Nesta versão do
    FastAPI os routers incluídos aparecem como _IncludedRouter: iter_route_contexts os achata
    (é o mesmo percurso que o gerador do OpenAPI faz)."""
    rotas = set()
    for ctx in iter_route_contexts(app.routes):
        if isinstance(ctx.original_route, APIRoute):
            rotas.update((m, ctx.path) for m in ctx.methods)
    return sorted(rotas)


def caminhos_nao_api() -> set[str]:
    return {
        ctx.path for ctx in iter_route_contexts(app.routes) if not isinstance(ctx.original_route, APIRoute)
    }


def rotas_protegidas() -> list[tuple[str, str]]:
    return [r for r in rotas_api() if r not in ROTAS_PUBLICAS]


def preencher(caminho: str, valor) -> str:
    return re.sub(r"\{[^}]+\}", str(valor), caminho)


def perfil_autorizado(rota: tuple[str, str]) -> str:
    """Um perfil que passa no RBAC da rota (Gerente quando possível)."""
    for perfil in ("Gerente", "Coordenador", "Supervisor", "Técnico"):
        if perfil in MATRIZ[rota]:
            return perfil
    raise AssertionError(rota)


def corpo_valido(rota: tuple[str, str], ids: dict) -> dict | None:
    """Corpo que passa na validação de cada escrita (None = sem corpo)."""
    corpos = {
        ("POST", "/usuarios"): {
            "perfil_id": ids["perfil_tecnico"],
            "matricula": "T900",
            "nome_usuario": "Técnico Novo",
            "cargo": "Técnico",
            "email_usuario": "novo@teste.local",
            "senha": "senha-nova-12345",
        },
        ("PATCH", "/usuarios/{id_usuario}"): {"cargo": "Cargo alterado"},
        ("POST", "/setores"): {"nome_setor": "Bombeamento"},
        ("PATCH", "/setores/{id_setor}"): {"descricao_setor": "Alterado"},
        ("POST", "/reservatorios"): {"setor_id": ids["setor"], "tag_ativo": "TQ-90", "nome_reservatorio": "Tanque 90"},
        ("PATCH", "/reservatorios/{id_reservatorio}"): {"nome_reservatorio": "Tanque alterado"},
        ("POST", "/solicitacoes-servico"): {"reservatorio_id": ids["tq1"], "descricao_problema": "Vazamento"},
        ("PATCH", "/solicitacoes-servico/{id_ss}"): {"prioridade": "Alta"},
        ("POST", "/solicitacoes-servico/{id_ss}/atribuir"): {"tecnico_responsavel_id": ids["T001"]},
        ("POST", "/solicitacoes-servico/{id_ss}/iniciar"): None,
        ("POST", "/solicitacoes-servico/{id_ss}/ordens-servico"): OS_VALIDA,
        ("POST", "/solicitacoes-servico/{id_ss}/validar"): {"aprovado": True},
        ("POST", "/preventivas"): {
            "reservatorio_id": ids["tq1"],
            "codigo_pmp": "PMP-900",
            "titulo_atividade": "Limpeza",
            "frequencia": "Mensal",
            "data_proxima_execucao": "2026-12-20",
        },
        ("PATCH", "/preventivas/{id_pmp}"): {"titulo_atividade": "Alterada"},
        ("POST", "/preventivas/{id_pmp}/concluir"): None,
    }
    return corpos.get(rota)


def chamar(client, metodo: str, caminho: str, headers: dict | None = None, corpo=None, **kw):
    if corpo is None and metodo in METODOS_ESCRITA:
        return client.request(metodo, caminho, headers=headers, **kw)
    return client.request(metodo, caminho, headers=headers, json=corpo, **kw)


@pytest.fixture
def cenario(session_factory):
    """Setor, reservatório TQ-01, técnico T002 e ids úteis (usuários por matrícula)."""
    with session_factory() as s:
        tecnico = s.scalar(select(Perfil).where(Perfil.nome_perfil == PerfilNome.TECNICO.value))
        s.add(
            Usuario(
                perfil_id=tecnico.id_perfil,
                matricula="T002",
                nome_usuario="Usuário T002",
                cargo="Técnico",
                email_usuario="t002@teste.local",
                senha_hash="hash-ficticio",
            )
        )
        setor = SetorPlanta(nome_setor="Utilidades")
        s.add(setor)
        s.flush()
        tq1 = Reservatorio(setor_id=setor.id_setor, tag_ativo="TQ-01", nome_reservatorio="Tanque 1")
        s.add(tq1)
        s.commit()
        ids = {u.matricula: u.id_usuario for u in s.scalars(select(Usuario))}
        ids.update(setor=setor.id_setor, tq1=tq1.id_reservatorio, perfil_tecnico=tecnico.id_perfil)
        return ids


@pytest.fixture
def audit_log(caplog):
    """Captura o logger de auditoria (ele não propaga para o root)."""
    logger = logging.getLogger("thaf.auditoria")
    logger.addHandler(caplog.handler)
    caplog.set_level(logging.INFO, logger="thaf.auditoria")
    yield caplog
    logger.removeHandler(caplog.handler)


def eventos(caplog) -> list[dict]:
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "thaf.auditoria"]
