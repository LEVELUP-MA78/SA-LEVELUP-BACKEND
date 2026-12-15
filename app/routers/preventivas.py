"""Plano de manutenção preventiva e calendário (RF05). Leitura: qualquer usuário autenticado.
Escrita: Gerente e Coordenador. Concluir: Gerente, Coordenador ou o técnico responsável.

'Atrasada' é CALCULADO na leitura (Agendada com data_proxima_execucao < hoje) e nunca é
gravado. Status gravado 'Concluída' = plano encerrado, fora do calendário (PROPOSTA).
RN-016 (preventiva no máximo semestral para água potável) NÃO é bloqueada: o schema não diz
se o reservatório é de água potável (PONTO EM ABERTO)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app import auditoria
from app.crud import Paginacao, commit_ou_conflito, http_404, http_409, paginar, validar_tecnico
from app.database import get_db
from app.deps import get_current_user, require_perfis
from app.models import ID_MAXIMO, PerfilNome, PlanoManutencaoPreventiva, Reservatorio, Usuario
from app.preventiva import STATUS_ENCERRADO, avancar, ocorrencias, status_efetivo
from app.relogio import hoje as relogio_hoje
from app.respostas import respostas
from app.schemas import (
    Calendario,
    Frequencia,
    OcorrenciaCalendario,
    Pagina,
    PreventivaCreate,
    PreventivaOut,
    PreventivaUpdate,
    StatusPMP,
)

router = APIRouter(prefix="/preventivas", tags=["preventivas"])

_ESCRITA = (PerfilNome.GERENTE, PerfilNome.COORDENADOR)
_escrita = require_perfis(*_ESCRITA)

JANELA_MAXIMA_DIAS = 366  # inicio e fim inclusive
RESERVATORIO_NAO_ENCONTRADO = "Reservatório não encontrado."
CODIGO_DUPLICADO = "Já existe uma preventiva com este codigo_pmp."

Plano = PlanoManutencaoPreventiva
# status NULL no banco vale como 'Agendada' (DEFAULT do schema).
_STATUS = func.coalesce(Plano.status, "Agendada")


def _out(p: Plano, hoje: date) -> PreventivaOut:
    return PreventivaOut.de(p, status_efetivo(p.status, p.data_proxima_execucao, hoje))


def _codigo_em_uso(db: Session, codigo: str, ignorar_id: int | None = None) -> bool:
    stmt = select(Plano.id_pmp).where(Plano.codigo_pmp == codigo)
    if ignorar_id is not None:
        stmt = stmt.where(Plano.id_pmp != ignorar_id)
    return db.scalar(stmt) is not None


def _erro_query(campo: str, msg: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=[{"loc": ["query", campo], "msg": msg, "type": "value_error"}],
    )


def _validar_referencias(db: Session, dados: dict, registrar) -> None:
    """Reservatório (404) e técnico responsável (404/422), quando informados."""
    try:
        if "reservatorio_id" in dados and db.get(Reservatorio, dados["reservatorio_id"]) is None:
            raise http_404(RESERVATORIO_NAO_ENCONTRADO)
        if dados.get("tecnico_responsavel_id") is not None:
            validar_tecnico(db, dados["tecnico_responsavel_id"], "tecnico_responsavel_id")
    except HTTPException as erro:
        registrar("nao_encontrado" if erro.status_code == status.HTTP_404_NOT_FOUND else "invalido")
        raise


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=PreventivaOut,
    summary="Cadastra plano de manutenção preventiva",
    description="Gerente e Coordenador. Nasce Agendada; codigo_pmp único (409).",
    responses=respostas(401, 403, 404, 409, 413),
)
def criar_preventiva(
    body: PreventivaCreate,
    request: Request,
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_escrita),
    hoje: date = Depends(relogio_hoje),
) -> PreventivaOut:
    def registrar(resultado: str, alvo_id: int | None = None) -> None:
        auditoria.registrar(request, autor, "preventiva.criar", "preventiva", alvo_id, resultado)

    dados = body.model_dump()
    _validar_referencias(db, dados, registrar)
    if _codigo_em_uso(db, body.codigo_pmp):
        registrar("conflito")
        raise http_409(CODIGO_DUPLICADO)
    plano = Plano(**dados, status="Agendada")
    db.add(plano)
    if not commit_ou_conflito(db):
        registrar("conflito")
        raise http_409(CODIGO_DUPLICADO)
    db.refresh(plano)
    registrar("sucesso", plano.id_pmp)
    return _out(plano, hoje)


@router.get(
    "",
    response_model=Pagina[PreventivaOut],
    summary="Lista planos de manutenção preventiva",
    description="Qualquer usuário autenticado. 'Atrasada' é calculada na leitura (Agendada com data no passado) e nunca gravada.",
    responses=respostas(401),
)
def listar_preventivas(
    pag: Paginacao = Depends(),
    status_: StatusPMP | None = Query(None, alias="status", description="Atrasada é calculada"),
    reservatorio_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    frequencia: Frequencia | None = Query(None),
    tecnico_responsavel_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
    hoje: date = Depends(relogio_hoje),
) -> dict:
    stmt = select(Plano).order_by(Plano.data_proxima_execucao, Plano.id_pmp)
    if status_ == "Atrasada":
        stmt = stmt.where(
            or_(_STATUS == "Atrasada", and_(_STATUS == "Agendada", Plano.data_proxima_execucao < hoje))
        )
    elif status_ == "Agendada":
        stmt = stmt.where(_STATUS == "Agendada", Plano.data_proxima_execucao >= hoje)
    elif status_ is not None:
        stmt = stmt.where(_STATUS == status_)
    if reservatorio_id is not None:
        stmt = stmt.where(Plano.reservatorio_id == reservatorio_id)
    if frequencia is not None:
        stmt = stmt.where(Plano.frequencia == frequencia)
    if tecnico_responsavel_id is not None:
        stmt = stmt.where(Plano.tecnico_responsavel_id == tecnico_responsavel_id)
    return paginar(db, stmt, pag, lambda p: _out(p, hoje))


# Declarada antes de /{id_pmp} para "calendario" não ser lido como id.
@router.get(
    "/calendario",
    response_model=Calendario,
    summary="Calendário de preventivas",
    responses=respostas(401),
)
def calendario(
    inicio: date = Query(..., description="AAAA-MM-DD"),
    fim: date = Query(..., description="AAAA-MM-DD, >= inicio; janela de até 366 dias"),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
    hoje: date = Depends(relogio_hoje),
) -> Calendario:
    """Ocorrências de cada plano não encerrado dentro de [inicio, fim], expandindo a
    frequência a partir de data_proxima_execucao (nada antes dela). Ordenado por data."""
    if fim < inicio:
        raise _erro_query("fim", "fim deve ser maior ou igual a inicio.")
    if (fim - inicio).days + 1 > JANELA_MAXIMA_DIAS:
        raise _erro_query("fim", f"A janela do calendário é de no máximo {JANELA_MAXIMA_DIAS} dias.")
    planos = db.scalars(
        select(Plano).where(_STATUS != STATUS_ENCERRADO, Plano.data_proxima_execucao <= fim)
    ).all()
    itens = []
    for p in planos:
        status_plano = status_efetivo(p.status, p.data_proxima_execucao, hoje)
        for k, data in ocorrencias(p.data_proxima_execucao, p.frequencia, inicio, fim):
            itens.append(
                OcorrenciaCalendario(
                    data=data,
                    preventiva_id=p.id_pmp,
                    codigo_pmp=p.codigo_pmp,
                    titulo_atividade=p.titulo_atividade,
                    reservatorio_id=p.reservatorio_id,
                    tecnico_responsavel_id=p.tecnico_responsavel_id,
                    frequencia=p.frequencia,
                    status_plano=status_plano,
                    atrasada=k == 0 and status_plano == "Atrasada",
                )
            )
    itens.sort(key=lambda o: (o.data, o.codigo_pmp, o.preventiva_id))
    return Calendario(inicio=inicio, fim=fim, items=itens)


@router.get(
    "/{id_pmp}",
    response_model=PreventivaOut,
    summary="Consulta plano de manutenção preventiva",
    description="Qualquer usuário autenticado.",
    responses=respostas(401, 404),
)
def obter_preventiva(
    id_pmp: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
    hoje: date = Depends(relogio_hoje),
) -> PreventivaOut:
    plano = db.get(Plano, id_pmp)
    if plano is None:
        raise http_404()
    return _out(plano, hoje)


@router.patch(
    "/{id_pmp}",
    response_model=PreventivaOut,
    summary="Atualiza plano de manutenção preventiva",
    description="Gerente e Coordenador. status aceita Agendada, Em Execução ou Concluída (Concluída = plano encerrado); Atrasada é calculada e não pode ser gravada (422).",
    responses=respostas(401, 403, 404, 409, 413),
)
def atualizar_preventiva(
    body: PreventivaUpdate,
    request: Request,
    id_pmp: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_escrita),
    hoje: date = Depends(relogio_hoje),
) -> PreventivaOut:
    dados = body.model_dump(exclude_unset=True)

    def registrar(resultado: str) -> None:
        auditoria.registrar(
            request, autor, "preventiva.atualizar", "preventiva", id_pmp, resultado, campos=list(dados)
        )

    plano = db.get(Plano, id_pmp)
    if plano is None:
        registrar("nao_encontrado")
        raise http_404()
    _validar_referencias(db, dados, registrar)
    if "codigo_pmp" in dados and _codigo_em_uso(db, dados["codigo_pmp"], ignorar_id=id_pmp):
        registrar("conflito")
        raise http_409(CODIGO_DUPLICADO)
    for campo, valor in dados.items():
        setattr(plano, campo, valor)
    if not commit_ou_conflito(db):
        registrar("conflito")
        raise http_409(CODIGO_DUPLICADO)
    db.refresh(plano)
    registrar("sucesso")
    return _out(plano, hoje)


@router.post(
    "/{id_pmp}/concluir",
    response_model=PreventivaOut,
    summary="Conclui a ocorrência pendente",
    responses=respostas(401, 403, 404, 409),
)
def concluir_preventiva(
    request: Request,
    id_pmp: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
    hoje: date = Depends(relogio_hoje),
) -> PreventivaOut:
    """Registra a execução da ocorrência pendente: data_proxima_execucao avança UM passo da
    frequência a partir da data agendada (não de hoje), mantendo a cadência fixa do
    calendário; o status volta a Agendada (PROPOSTA)."""

    def registrar(resultado: str) -> None:
        auditoria.registrar(request, user, "preventiva.concluir", "preventiva", id_pmp, resultado)

    plano = db.get(Plano, id_pmp, with_for_update=True)
    if plano is None:
        registrar("nao_encontrado")
        raise http_404()
    pode = user.perfil.nome_perfil in {p.value for p in _ESCRITA} or user.id_usuario == plano.tecnico_responsavel_id
    if not pode:
        registrar("proibido")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas Gerente, Coordenador ou o técnico responsável podem concluir a preventiva.",
        )
    if plano.status == STATUS_ENCERRADO:
        registrar("conflito")
        raise http_409("Preventiva encerrada (status Concluída) não pode ser concluída de novo.")
    plano.data_proxima_execucao = avancar(plano.data_proxima_execucao, plano.frequencia)
    plano.status = "Agendada"
    db.commit()
    db.refresh(plano)
    registrar("sucesso")
    return _out(plano, hoje)
