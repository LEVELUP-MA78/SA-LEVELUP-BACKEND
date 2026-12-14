"""Consulta de ordens de serviço (RF02). A OS é criada em POST /solicitacoes-servico/{id}/ordens-servico.
Gerente, Coordenador e Supervisor veem todas; os demais perfis (Técnico) só as que executaram
(as outras respondem 404)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crud import Paginacao, http_404, paginar
from app.database import get_db
from app.deps import get_current_user
from app.models import ID_MAXIMO, OrdemServico, Usuario
from app.respostas import respostas
from app.routers.solicitacoes import ve_tudo
from app.schemas import OrdemServicoOut, Pagina

router = APIRouter(prefix="/ordens-servico", tags=["ordens-servico"])


@router.get(
    "",
    response_model=Pagina[OrdemServicoOut],
    summary="Lista ordens de serviço",
    description="Gerente, Coordenador e Supervisor veem todas; os demais perfis só as que executaram. Paginado; filtros por reservatório, executor e período.",
    responses=respostas(401),
)
def listar_ordens(
    pag: Paginacao = Depends(),
    reservatorio_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    tecnico_executor_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    data_inicial: date | None = Query(None, description="data_execucao >= data_inicial"),
    data_final: date | None = Query(None, description="data_execucao <= data_final"),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> dict:
    if data_inicial is not None and data_final is not None and data_final < data_inicial:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=[
                {
                    "loc": ["query", "data_final"],
                    "msg": "data_final deve ser maior ou igual a data_inicial.",
                    "type": "value_error",
                }
            ],
        )
    stmt = select(OrdemServico).order_by(OrdemServico.data_execucao, OrdemServico.id_os)
    if not ve_tudo(user):
        stmt = stmt.where(OrdemServico.tecnico_executor_id == user.id_usuario)
    if reservatorio_id is not None:
        stmt = stmt.where(OrdemServico.reservatorio_id == reservatorio_id)
    if tecnico_executor_id is not None:
        stmt = stmt.where(OrdemServico.tecnico_executor_id == tecnico_executor_id)
    if data_inicial is not None:
        stmt = stmt.where(OrdemServico.data_execucao >= data_inicial)
    if data_final is not None:
        stmt = stmt.where(OrdemServico.data_execucao <= data_final)
    return paginar(db, stmt, pag, OrdemServicoOut.de)


@router.get(
    "/{id_os}",
    response_model=OrdemServicoOut,
    summary="Consulta ordem de serviço",
    description="Fora da visibilidade do perfil responde 404.",
    responses=respostas(401, 404),
)
def obter_ordem(
    id_os: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> OrdemServicoOut:
    os_ = db.get(OrdemServico, id_os)
    if os_ is None or (not ve_tudo(user) and os_.tecnico_executor_id != user.id_usuario):
        raise http_404()
    return OrdemServicoOut.de(os_)
