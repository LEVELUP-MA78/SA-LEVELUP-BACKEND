"""GET /tecnicos (PROPOSTA): usuários ATIVOS com perfil Técnico, para escolher responsável/executor.
Acesso: Gerente, Coordenador e Supervisor."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crud import Paginacao, paginar
from app.database import get_db
from app.deps import require_perfis
from app.models import Perfil, PerfilNome, Usuario
from app.respostas import respostas
from app.schemas import Pagina, UsuarioOut

router = APIRouter(prefix="/tecnicos", tags=["tecnicos"])


@router.get(
    "",
    response_model=Pagina[UsuarioOut],
    summary="Lista técnicos ativos (PROPOSTA)",
    description="Gerente, Coordenador e Supervisor. Usuários ativos com perfil Técnico, para escolher responsável.",
    responses=respostas(401, 403),
)
def listar_tecnicos(
    pag: Paginacao = Depends(),
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_perfis(PerfilNome.GERENTE, PerfilNome.COORDENADOR, PerfilNome.SUPERVISOR)),
) -> dict:
    stmt = (
        select(Usuario)
        .join(Perfil, Usuario.perfil_id == Perfil.id_perfil)
        .where(Perfil.nome_perfil == PerfilNome.TECNICO.value, Usuario.ativo.is_(True))
        .order_by(Usuario.nome_usuario, Usuario.id_usuario)
    )
    return paginar(db, stmt, pag, UsuarioOut.de)
