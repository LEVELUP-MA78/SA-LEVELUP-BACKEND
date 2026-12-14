"""Aplicação FastAPI: registra os routers. Sem endpoints de comando físico."""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import __version__
from app.auditoria import MiddlewareAuditoria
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

app = FastAPI(
    title="THAF - API de Manutenção",
    version=__version__,
    description="Dados SIMULADOS (CLP simulado no CODESYS). A API não envia comandos físicos.",
    max_body_size=TAMANHO_MAXIMO_CORPO,
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(exemplo.router)
app.include_router(usuarios.router)
app.include_router(tecnicos.router)
app.include_router(setores.router)
app.include_router(reservatorios.router)
app.include_router(perfis.router)
app.include_router(solicitacoes.router)
app.include_router(ordens_servico.router)
app.include_router(preventivas.router)

# Toda escrita deixa registro de auditoria, inclusive as recusadas antes da rota (401/403/422).
app.add_middleware(MiddlewareAuditoria)

ERRO_INTERNO = "Erro interno do servidor."
_log_erros = logging.getLogger("thaf.erros")


@app.exception_handler(RequestValidationError)
async def erro_de_validacao(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 no formato padrão (loc, msg, type, ctx), SEM o campo 'input': ele ecoava o valor
    recusado, e uma senha curta ou longa demais voltava na resposta."""
    erros = [{k: v for k, v in erro.items() if k != "input"} for erro in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(erros)})


@app.exception_handler(Exception)
async def erro_interno(request: Request, exc: Exception) -> JSONResponse:
    """500 genérico: sem stack trace, SQL nem caminho de arquivo na resposta. O detalhe vai
    só para o log interno (método e caminho, sem query string nem corpo)."""
    _log_erros.error("Erro interno em %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": ERRO_INTERNO})
