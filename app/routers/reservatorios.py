"""Reservatórios (RF01) e situação atual (RF03). Leitura: qualquer usuário autenticado.
Escrita: Gerente e Coordenador. Sem DELETE.

Inativação PROVISÓRIA: status_operacional = 'Parado' (não existe coluna "ativo" em
reservatorios; PONTO EM ABERTO). Esta API só LÊ leituras_telemetria (dados SIMULADOS):
não grava telemetria nem alarmes e não envia comando físico."""

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auditoria
from app.crud import Paginacao, commit_ou_conflito, http_404, http_409, paginar
from app.database import get_db
from app.deps import get_current_user, require_perfis
from app.models import ID_MAXIMO, STATUS_INATIVO, LeituraTelemetria, PerfilNome, Reservatorio, SetorPlanta, Usuario
from app.respostas import respostas
from app.schemas import (
    LeituraAtualOut,
    Pagina,
    ReservatorioCreate,
    ReservatorioOut,
    ReservatorioUpdate,
    SituacaoAtualOut,
    StatusOperacional,
)

router = APIRouter(prefix="/reservatorios", tags=["reservatorios"])

_escrita = require_perfis(PerfilNome.GERENTE, PerfilNome.COORDENADOR)

SETOR_NAO_ENCONTRADO = "Setor não encontrado."
TAG_DUPLICADA = "Já existe um reservatório com esta tag_ativo."


def _tag_em_uso(db: Session, tag: str, ignorar_id: int | None = None) -> bool:
    stmt = select(Reservatorio.id_reservatorio).where(Reservatorio.tag_ativo == tag)
    if ignorar_id is not None:
        stmt = stmt.where(Reservatorio.id_reservatorio != ignorar_id)
    return db.scalar(stmt) is not None


def _erro_limites() -> HTTPException:
    # Mesmo formato do 422 de validação do FastAPI (ValidationErrorBody do OpenAPI).
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=[
            {
                "loc": ["body", "nivel_alerta_minimo_pct"],
                "msg": "nivel_alerta_minimo_pct deve ser menor que nivel_alerta_maximo_pct.",
                "type": "value_error",
            }
        ],
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ReservatorioOut,
    summary="Cadastra reservatório",
    description="Gerente e Coordenador. tag_ativo única (409); setor inexistente (404); nível mínimo menor que o máximo (422).",
    responses=respostas(401, 403, 404, 409, 413),
)
def criar_reservatorio(
    body: ReservatorioCreate,
    request: Request,
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_escrita),
) -> ReservatorioOut:
    def _registrar(resultado: str, alvo_id: int | None = None) -> None:
        auditoria.registrar(request, autor, "reservatorio.criar", "reservatorio", alvo_id, resultado)

    if db.get(SetorPlanta, body.setor_id) is None:
        _registrar("nao_encontrado")
        raise http_404(SETOR_NAO_ENCONTRADO)
    if _tag_em_uso(db, body.tag_ativo):
        _registrar("conflito")
        raise http_409(TAG_DUPLICADA)
    reservatorio = Reservatorio(**body.model_dump())
    db.add(reservatorio)
    if not commit_ou_conflito(db):
        _registrar("conflito")
        raise http_409(TAG_DUPLICADA)
    db.refresh(reservatorio)
    _registrar("sucesso", reservatorio.id_reservatorio)
    return ReservatorioOut.de(reservatorio)


@router.get(
    "",
    response_model=Pagina[ReservatorioOut],
    summary="Lista reservatórios",
    description="Qualquer usuário autenticado. Paginado; filtros por setor, status operacional e tag.",
    responses=respostas(401),
)
def listar_reservatorios(
    pag: Paginacao = Depends(),
    setor_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    status_operacional: StatusOperacional | None = Query(None, description="'Parado' = inativados (provisório)"),
    tag_ativo: str | None = Query(None, max_length=20),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
) -> dict:
    stmt = select(Reservatorio).order_by(Reservatorio.id_reservatorio)
    if setor_id is not None:
        stmt = stmt.where(Reservatorio.setor_id == setor_id)
    if status_operacional is not None:
        stmt = stmt.where(Reservatorio.status_operacional == status_operacional)
    if tag_ativo is not None:
        stmt = stmt.where(Reservatorio.tag_ativo == tag_ativo.strip())
    return paginar(db, stmt, pag, ReservatorioOut.de)


@router.get(
    "/{id_reservatorio}",
    response_model=ReservatorioOut,
    summary="Consulta reservatório",
    description="Qualquer usuário autenticado.",
    responses=respostas(401, 404),
)
def obter_reservatorio(
    id_reservatorio: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
) -> ReservatorioOut:
    reservatorio = db.get(Reservatorio, id_reservatorio)
    if reservatorio is None:
        raise http_404()
    return ReservatorioOut.de(reservatorio)


@router.patch(
    "/{id_reservatorio}",
    response_model=ReservatorioOut,
    summary="Atualiza ou inativa reservatório",
    description="Gerente e Coordenador. Inativação PROVISÓRIA: status_operacional = 'Parado' (não existe coluna ativo em reservatorios).",
    responses=respostas(401, 403, 404, 409, 413),
)
def atualizar_reservatorio(
    body: ReservatorioUpdate,
    request: Request,
    id_reservatorio: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_escrita),
) -> ReservatorioOut:
    dados = body.model_dump(exclude_unset=True)
    acao = "reservatorio.inativar" if dados.get("status_operacional") == STATUS_INATIVO else "reservatorio.atualizar"

    def _registrar(resultado: str) -> None:
        auditoria.registrar(
            request, autor, acao, "reservatorio", id_reservatorio, resultado, campos=list(dados)
        )

    reservatorio = db.get(Reservatorio, id_reservatorio)
    if reservatorio is None:
        _registrar("nao_encontrado")
        raise http_404()
    minimo = dados.get("nivel_alerta_minimo_pct", reservatorio.nivel_alerta_minimo_pct)
    maximo = dados.get("nivel_alerta_maximo_pct", reservatorio.nivel_alerta_maximo_pct)
    if minimo >= maximo:
        _registrar("invalido")
        raise _erro_limites()
    if "setor_id" in dados and db.get(SetorPlanta, dados["setor_id"]) is None:
        _registrar("nao_encontrado")
        raise http_404(SETOR_NAO_ENCONTRADO)
    if "tag_ativo" in dados and _tag_em_uso(db, dados["tag_ativo"], ignorar_id=id_reservatorio):
        _registrar("conflito")
        raise http_409(TAG_DUPLICADA)

    for campo, valor in dados.items():
        setattr(reservatorio, campo, valor)
    if not commit_ou_conflito(db):
        _registrar("conflito")
        raise http_409(TAG_DUPLICADA)
    db.refresh(reservatorio)
    _registrar("sucesso")
    return ReservatorioOut.de(reservatorio)


@router.get(
    "/{id_reservatorio}/situacao-atual",
    response_model=SituacaoAtualOut,
    summary="Situação atual do reservatório",
    responses=respostas(401, 404),
)
def situacao_atual(
    id_reservatorio: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
) -> SituacaoAtualOut:
    """RF03: nível (%), vazão e estado da ÚLTIMA leitura SIMULADA + status_operacional.
    leitura = null se o reservatório ainda não tem leitura."""
    reservatorio = db.get(Reservatorio, id_reservatorio)
    if reservatorio is None:
        raise http_404()
    ultima = db.scalars(
        select(LeituraTelemetria)
        .where(LeituraTelemetria.reservatorio_id == id_reservatorio)
        # registrado_em tem resolução de segundo: desempata pelo id (ordem de inserção).
        .order_by(LeituraTelemetria.registrado_em.desc(), LeituraTelemetria.id_leitura.desc())
        .limit(1)
    ).first()
    return SituacaoAtualOut(
        reservatorio_id=reservatorio.id_reservatorio,
        tag_ativo=reservatorio.tag_ativo,
        nome_reservatorio=reservatorio.nome_reservatorio,
        status_operacional=reservatorio.status_operacional,
        leitura=None
        if ultima is None
        else LeituraAtualOut(
            nivel_percentual=ultima.nivel_percentual,
            vazao=ultima.vazao,
            estado=ultima.estado,
            registrado_em=ultima.registrado_em,
        ),
    )
