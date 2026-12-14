"""GET /perfis (lacuna da S2-A): perfis cadastrados, para montar o formulário de usuário.
Qualquer usuário autenticado. Somente leitura."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Perfil, Usuario
from app.respostas import respostas
from app.schemas import PerfilOut

router = APIRouter(prefix="/perfis", tags=["perfis"])


@router.get(
    "",
    response_model=list[PerfilOut],
    summary="Lista perfis",
    description="Qualquer usuário autenticado. Somente leitura (para montar o formulário de usuário).",
    responses=respostas(401),
)
def listar_perfis(
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
) -> list[PerfilOut]:
    return [PerfilOut.de(p) for p in db.scalars(select(Perfil).order_by(Perfil.id_perfil))]
