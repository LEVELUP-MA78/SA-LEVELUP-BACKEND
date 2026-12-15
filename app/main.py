"""Aplicação FastAPI: registra os routers. Sem endpoints de comando físico.

criar_app() lê do ambiente o que muda a montagem (documentação e CORS); a validação da
configuração (chave JWT forte etc.) roda na inicialização e impede a API de subir
insegura. app = criar_app() é o objeto que o uvicorn usa (app.main:app)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import API_VERSION
from app.auditoria import MiddlewareAuditoria
from app.cabecalhos_seguranca import MiddlewareCabecalhosSeguranca
from app.config import docs_habilitada, get_cors_origens, validar_configuracao
from app.routers import (
    auth,
    exemplo,
    health,
    ordens_servico,
    perfis,
    preventivas,
    reservatorios,
    setores,
    solicitacoes,
    tecnicos,
    usuarios,
)

# Teto do corpo da requisição (413 acima disso). O maior corpo legítimo tem alguns textos
# de até 5000 caracteres; 1 MiB dá folga e impede corpos gigantes.
TAMANHO_MAXIMO_CORPO = 1024 * 1024

ERRO_INTERNO = "Erro interno do servidor."
_log_erros = logging.getLogger("thaf.erros")


@asynccontextmanager
async def _ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
    validar_configuracao()  # RuntimeError aqui = a API não sobe
    yield


async def erro_de_validacao(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 no formato padrão (loc, msg, type, ctx), SEM o campo 'input': ele ecoava o valor
    recusado, e uma senha curta ou longa demais voltava na resposta."""
    erros = [{k: v for k, v in erro.items() if k != "input"} for erro in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(erros)})


async def erro_interno(request: Request, exc: Exception) -> JSONResponse:
    """500 genérico: sem stack trace, SQL nem caminho de arquivo na resposta. O detalhe vai
    só para o log interno (método e caminho, sem query string nem corpo)."""
    _log_erros.error("Erro interno em %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": ERRO_INTERNO})


DESCRICAO = """Dados SIMULADOS (CLP simulado no CODESYS). A API não envia comandos físicos.

- Autenticação: POST /auth/login devolve um JWT; as demais rotas (exceto /health) exigem
  `Authorization: Bearer <token>`. Sem token ou com token inválido: 401.
- Autorização: o perfil é lido do banco a cada requisição; perfil sem permissão: 403.
  Usuário inativado perde o acesso na hora, mesmo com token ainda válido.
- Erros: corpo `{"detail": "..."}`; validação 422 no formato padrão do FastAPI (sem ecoar o
  valor enviado); 500 sempre com mensagem genérica.
- Cabeçalhos de segurança em toda resposta (X-Content-Type-Options, X-Frame-Options,
  Referrer-Policy) e Cache-Control: no-store no login e nas respostas autenticadas.
- Contrato vigente: este documento (docs/openapi.json), versão CONGELADA 1.0.0-rc1 (ver
  docs/CONGELAMENTO-API.md). O docs/openapi-inicial.yaml é o contrato INICIAL da T04-S1-A,
  mantido só como histórico."""

TAGS = [
    {"name": "health", "description": "Verificação de disponibilidade (pública)."},
    {"name": "auth", "description": "Login e emissão do JWT (pública, com limite de tentativas)."},
    {"name": "exemplo-rbac", "description": "Rota de exemplo do RBAC."},
    {"name": "usuarios", "description": "Usuários (RF06-RF09). Só Gerente."},
    {"name": "tecnicos", "description": "Técnicos ativos, para atribuição."},
    {"name": "setores", "description": "Setores da planta (RF01)."},
    {"name": "reservatorios", "description": "Reservatórios (RF01) e situação atual com dados SIMULADOS (RF03)."},
    {"name": "perfis", "description": "Perfis cadastrados (somente leitura)."},
    {"name": "solicitacoes-servico", "description": "Solicitações de serviço, OS e aceite técnico (RF02, RF13, RN-020)."},
    {"name": "ordens-servico", "description": "Consulta de ordens de serviço (RF02)."},
    {"name": "preventivas", "description": "Plano de manutenção preventiva e calendário (RF05)."},
]


class _AppComCabecalhos(FastAPI):
    """FastAPI cuja pilha de middlewares fica DENTRO de MiddlewareCabecalhosSeguranca.

    add_middleware não basta: o 413 (limite do corpo, AppBodyLimitMiddleware) e o 500
    (ServerErrorMiddleware) são respondidos por camadas que o FastAPI põe por fora dos
    middlewares da aplicação. Envolvendo a pilha inteira, toda resposta leva os cabeçalhos."""

    def build_middleware_stack(self):
        return MiddlewareCabecalhosSeguranca(super().build_middleware_stack())


def criar_app() -> FastAPI:
    docs = docs_habilitada()
    nova = _AppComCabecalhos(
        title="THAF - API de Manutenção",
        version=API_VERSION,
        description=DESCRICAO,
        openapi_tags=TAGS,
        max_body_size=TAMANHO_MAXIMO_CORPO,
        lifespan=_ciclo_de_vida,
        # API_DOCS_HABILITADA=false: /docs, /redoc e /openapi.json deixam de existir (404).
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )

    for modulo in (
        health,
        auth,
        exemplo,
        usuarios,
        tecnicos,
        setores,
        reservatorios,
        perfis,
        solicitacoes,
        ordens_servico,
        preventivas,
    ):
        nova.include_router(modulo.router)

    # Toda escrita deixa registro de auditoria, inclusive as recusadas antes da rota (401/403/422).
    nova.add_middleware(MiddlewareAuditoria)
    if origens := get_cors_origens():
        # Token vai no cabeçalho Authorization, não em cookie: credenciais desligadas, e
        # nunca '*' (get_cors_origens recusa).
        nova.add_middleware(
            CORSMiddleware,
            allow_origins=origens,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Retry-After"],
        )

    nova.add_exception_handler(RequestValidationError, erro_de_validacao)
    nova.add_exception_handler(Exception, erro_interno)
    return nova


app = criar_app()
