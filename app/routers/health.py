"""GET /health: verifica se a API está no ar (não consulta o banco)."""

from fastapi import APIRouter

from app import __version__
from app.schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def get_health() -> Health:
    return Health(status="ok", version=__version__)
