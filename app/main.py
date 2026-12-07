"""Aplicação FastAPI: registra os routers. Sem endpoints de comando físico."""

from fastapi import FastAPI

from app import __version__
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

app = FastAPI(
    title="THAF - API de Manutenção",
    version=__version__,
    description="Dados SIMULADOS (CLP simulado no CODESYS). A API não envia comandos físicos.",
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
