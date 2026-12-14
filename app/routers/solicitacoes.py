"""Solicitações de serviço e registro de OS (RF02) com aceite técnico (RF13, RN-020).

Fluxo (PROPOSTA): Aberta -> Em Análise (atribuir) -> Em Execução (iniciar) ->
Aguardando Validação (registrar OS) -> Concluída (validar, aprovado). Reprovada volta de
Aguardando Validação para Em Execução. Qualquer outra transição = 409, e SÓ a rota de
validação grava 'Concluída'. 'Aguardando Peças' ainda não tem rota (PONTO EM ABERTO).

solicitante_id, tecnico_executor_id e aprovador_id vêm SEMPRE do usuário autenticado.
Visibilidade (PROPOSTA): Gerente, Coordenador e Supervisor veem todas; os demais perfis
(Técnico) só as atribuídas a eles; as outras respondem 404, como se não existissem.
Dados SIMULADOS: nenhuma rota envia comando físico nem grava telemetria, alarmes ou estoque."""

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auditoria
from app.crud import Paginacao, http_404, http_409, paginar, validar_tecnico
from app.database import get_db
from app.deps import get_current_user, require_perfis
from app.models import ID_MAXIMO, OrdemServico, PerfilNome, Reservatorio, SolicitacaoServico, Usuario
from app.respostas import respostas
from app.schemas import (
    AtribuirTecnico,
    OrdemServicoCreate,
    OrdemServicoOut,
    Pagina,
    Prioridade,
    SolicitacaoCreate,
    SolicitacaoOut,
    SolicitacaoUpdate,
    StatusSS,
    ValidacaoSolicitacao,
)

router = APIRouter(prefix="/solicitacoes-servico", tags=["solicitacoes-servico"])

GESTORES = (PerfilNome.GERENTE, PerfilNome.COORDENADOR, PerfilNome.SUPERVISOR)
_gestores = require_perfis(*GESTORES)
# RF13/RN-020: aceite técnico só por Supervisor ou Coordenador.
_validadores = require_perfis(PerfilNome.SUPERVISOR, PerfilNome.COORDENADOR)

TRANSICOES = frozenset(
    {
        ("Aberta", "Em Análise"),
        ("Em Análise", "Em Execução"),
        ("Em Execução", "Aguardando Validação"),
        ("Aguardando Validação", "Concluída"),
        ("Aguardando Validação", "Em Execução"),  # reprovada
    }
)
EDITAVEIS = ("Aberta", "Em Análise")

RESERVATORIO_NAO_ENCONTRADO = "Reservatório não encontrado."
SO_RESPONSAVEL = "Apenas o técnico responsável pela solicitação pode executar esta ação."


def ve_tudo(user: Usuario) -> bool:
    """Gerente, Coordenador e Supervisor veem todas as SS e OS; os demais, só as suas."""
    return user.perfil.nome_perfil in {p.value for p in GESTORES}


def _carregar(db: Session, id_ss: int, user: Usuario, *, travar: bool = False) -> SolicitacaoServico:
    # travar: SELECT ... FOR UPDATE no MySQL (duas transições simultâneas não passam juntas).
    ss = db.get(SolicitacaoServico, id_ss, with_for_update=travar)
    if ss is None or (not ve_tudo(user) and ss.tecnico_responsavel_id != user.id_usuario):
        raise http_404()
    return ss


def _mudar_status(ss: SolicitacaoServico, de: str, para: str) -> None:
    assert (de, para) in TRANSICOES, (de, para)
    if ss.status != de:
        raise http_409(f"Transição de status inválida: {ss.status} → {para}.")
    ss.status = para


def _proibido(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _auditor(request: Request, autor: Usuario, acao: str, alvo_id: int | None, campos: list[str] | None = None):
    def _registrar(resultado: str, alvo: int | None = alvo_id) -> None:
        auditoria.registrar(request, autor, acao, "solicitacao_servico", alvo, resultado, campos=campos)

    return _registrar


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SolicitacaoOut,
    summary="Abre solicitação de serviço",
    description="Gerente, Coordenador e Supervisor. Nasce Aberta; solicitante_id é sempre o usuário autenticado.",
    responses=respostas(401, 403, 404, 413),
)
def criar_solicitacao(
    body: SolicitacaoCreate,
    request: Request,
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_gestores),
) -> SolicitacaoOut:
    registrar = _auditor(request, autor, "solicitacao.criar", None)
    if db.get(Reservatorio, body.reservatorio_id) is None:
        registrar("nao_encontrado")
        raise http_404(RESERVATORIO_NAO_ENCONTRADO)
    ss = SolicitacaoServico(**body.model_dump(), solicitante_id=autor.id_usuario, status="Aberta")
    db.add(ss)
    db.commit()
    db.refresh(ss)
    registrar("sucesso", ss.id_ss)
    return SolicitacaoOut.de(ss)


@router.get(
    "",
    response_model=Pagina[SolicitacaoOut],
    summary="Lista solicitações de serviço",
    description="Gerente, Coordenador e Supervisor veem todas; os demais perfis só as atribuídas a eles. Paginado.",
    responses=respostas(401),
)
def listar_solicitacoes(
    pag: Paginacao = Depends(),
    status_: StatusSS | None = Query(None, alias="status"),
    prioridade: Prioridade | None = Query(None),
    reservatorio_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    tecnico_responsavel_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> dict:
    stmt = select(SolicitacaoServico).order_by(SolicitacaoServico.id_ss)
    if not ve_tudo(user):
        stmt = stmt.where(SolicitacaoServico.tecnico_responsavel_id == user.id_usuario)
    if status_ is not None:
        stmt = stmt.where(SolicitacaoServico.status == status_)
    if prioridade is not None:
        stmt = stmt.where(SolicitacaoServico.prioridade == prioridade)
    if reservatorio_id is not None:
        stmt = stmt.where(SolicitacaoServico.reservatorio_id == reservatorio_id)
    if tecnico_responsavel_id is not None:
        stmt = stmt.where(SolicitacaoServico.tecnico_responsavel_id == tecnico_responsavel_id)
    return paginar(db, stmt, pag, SolicitacaoOut.de)


@router.get(
    "/{id_ss}",
    response_model=SolicitacaoOut,
    summary="Consulta solicitação de serviço",
    description="Fora da visibilidade do perfil responde 404.",
    responses=respostas(401, 404),
)
def obter_solicitacao(
    id_ss: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> SolicitacaoOut:
    return SolicitacaoOut.de(_carregar(db, id_ss, user))


@router.patch(
    "/{id_ss}",
    response_model=SolicitacaoOut,
    summary="Edita solicitação de serviço",
    description="Gerente, Coordenador e Supervisor, só com status Aberta ou Em Análise (409 nos demais). Status não é editável aqui.",
    responses=respostas(401, 403, 404, 409, 413),
)
def atualizar_solicitacao(
    body: SolicitacaoUpdate,
    request: Request,
    id_ss: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_gestores),
) -> SolicitacaoOut:
    dados = body.model_dump(exclude_unset=True)
    registrar = _auditor(request, autor, "solicitacao.atualizar", id_ss, campos=list(dados))
    try:
        ss = _carregar(db, id_ss, autor, travar=True)
    except HTTPException:
        registrar("nao_encontrado")
        raise
    if ss.status not in EDITAVEIS:
        registrar("conflito")
        raise http_409(f"A solicitação só pode ser alterada com status {' ou '.join(EDITAVEIS)}.")
    for campo, valor in dados.items():
        setattr(ss, campo, valor)
    db.commit()
    db.refresh(ss)
    registrar("sucesso")
    return SolicitacaoOut.de(ss)


@router.post(
    "/{id_ss}/atribuir",
    response_model=SolicitacaoOut,
    summary="Atribui técnico responsável",
    responses=respostas(401, 403, 404, 409, 413),
)
def atribuir_tecnico(
    body: AtribuirTecnico,
    request: Request,
    id_ss: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_gestores),
) -> SolicitacaoOut:
    """Aberta -> Em Análise. Em Análise aceita reatribuição sem mudar o status (PROPOSTA)."""
    registrar = _auditor(request, autor, "solicitacao.atribuir", id_ss)
    try:
        ss = _carregar(db, id_ss, autor, travar=True)
        validar_tecnico(db, body.tecnico_responsavel_id, "tecnico_responsavel_id")
    except HTTPException as erro:
        registrar("nao_encontrado" if erro.status_code == status.HTTP_404_NOT_FOUND else "invalido")
        raise
    if ss.status == "Aberta":
        _mudar_status(ss, "Aberta", "Em Análise")
    elif ss.status != "Em Análise":
        registrar("conflito")
        raise http_409(f"Não é possível atribuir técnico com status {ss.status}.")
    ss.tecnico_responsavel_id = body.tecnico_responsavel_id
    db.commit()
    db.refresh(ss)
    registrar("sucesso")
    return SolicitacaoOut.de(ss)


def _carregar_do_responsavel(db: Session, id_ss: int, user: Usuario, registrar) -> SolicitacaoServico:
    try:
        ss = _carregar(db, id_ss, user, travar=True)
    except HTTPException:
        registrar("nao_encontrado")
        raise
    if ss.tecnico_responsavel_id != user.id_usuario:
        registrar("proibido")
        raise _proibido(SO_RESPONSAVEL)
    return ss


@router.post(
    "/{id_ss}/iniciar",
    response_model=SolicitacaoOut,
    summary="Inicia a execução",
    responses=respostas(401, 403, 404, 409),
)
def iniciar_execucao(
    request: Request,
    id_ss: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> SolicitacaoOut:
    """Em Análise -> Em Execução, só pelo técnico responsável."""
    registrar = _auditor(request, user, "solicitacao.iniciar", id_ss)
    ss = _carregar_do_responsavel(db, id_ss, user, registrar)
    try:
        _mudar_status(ss, "Em Análise", "Em Execução")
    except HTTPException:
        registrar("conflito")
        raise
    db.commit()
    db.refresh(ss)
    registrar("sucesso")
    return SolicitacaoOut.de(ss)


@router.post(
    "/{id_ss}/ordens-servico",
    status_code=status.HTTP_201_CREATED,
    response_model=OrdemServicoOut,
    summary="Registra a ordem de serviço executada",
    responses=respostas(401, 403, 404, 409, 413),
)
def registrar_ordem_servico(
    body: OrdemServicoCreate,
    request: Request,
    id_ss: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> OrdemServicoOut:
    """Registra a OS executada e manda a solicitação para Aguardando Validação.
    pecas_utilizadas é só texto: a baixa de estoque é da T05-S2-B."""
    registrar = _auditor(request, user, "ordem_servico.registrar", id_ss)
    ss = _carregar_do_responsavel(db, id_ss, user, registrar)
    try:
        _mudar_status(ss, "Em Execução", "Aguardando Validação")
    except HTTPException:
        registrar("conflito")
        raise
    os_ = OrdemServico(
        **body.model_dump(),
        solicitacao_id=ss.id_ss,
        reservatorio_id=ss.reservatorio_id,
        tecnico_executor_id=user.id_usuario,
    )
    db.add(os_)
    db.commit()
    db.refresh(os_)
    auditoria.registrar(request, user, "ordem_servico.registrar", "ordem_servico", os_.id_os, "sucesso")
    return OrdemServicoOut.de(os_)


@router.post(
    "/{id_ss}/validar",
    response_model=SolicitacaoOut,
    summary="Aceite técnico (aprova ou reprova)",
    responses=respostas(401, 403, 404, 409, 413),
)
def validar_solicitacao(
    body: ValidacaoSolicitacao,
    request: Request,
    id_ss: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_validadores),
) -> SolicitacaoOut:
    """Aceite técnico (RF13/RN-020). Aprovado: Concluída e aprovador_id = autor.
    Reprovado: volta para Em Execução. Quem executou (ou é o responsável) não valida."""
    acao = "solicitacao.aprovar" if body.aprovado else "solicitacao.reprovar"
    registrar = _auditor(request, autor, acao, id_ss)
    try:
        ss = _carregar(db, id_ss, autor, travar=True)
    except HTTPException:
        registrar("nao_encontrado")
        raise
    if ss.status != "Aguardando Validação":
        registrar("conflito")
        raise http_409(f"Só é possível validar com status Aguardando Validação (atual: {ss.status}).")
    executores = set(
        db.scalars(select(OrdemServico.tecnico_executor_id).where(OrdemServico.solicitacao_id == ss.id_ss))
    )
    if autor.id_usuario in executores or autor.id_usuario == ss.tecnico_responsavel_id:
        registrar("proibido")
        raise _proibido("Quem executou a OS não pode validá-la.")
    if body.aprovado:
        _mudar_status(ss, "Aguardando Validação", "Concluída")
        ss.aprovador_id = autor.id_usuario
    else:
        _mudar_status(ss, "Aguardando Validação", "Em Execução")
    db.commit()
    db.refresh(ss)
    registrar("sucesso")
    return SolicitacaoOut.de(ss)
