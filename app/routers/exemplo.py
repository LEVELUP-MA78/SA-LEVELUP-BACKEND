"""Rota protegida de EXEMPLO do RBAC básico. Remover quando as rotas reais (ex. /users) existirem."""

from fastapi import APIRouter, Depends

from app.deps import require_perfis
from app.models import PerfilNome, Usuario
from app.respostas import respostas

router = APIRouter(prefix="/exemplo", tags=["exemplo-rbac"])


@router.get(
    "/restrito",
    summary="Rota de exemplo do RBAC",
    description="Exemplo do RBAC básico: só Gerente e Coordenador. Remover quando não for mais útil.",
    responses=respostas(401, 403),
)
def rota_restrita(
    user: Usuario = Depends(require_perfis(PerfilNome.GERENTE, PerfilNome.COORDENADOR)),
) -> dict:
    return {"detail": "Acesso permitido.", "perfil": user.perfil.nome_perfil}
