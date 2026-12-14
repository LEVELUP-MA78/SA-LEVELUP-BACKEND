"""Setores da planta (setores_planta, RF01). Leitura: qualquer usuário autenticado.
Escrita: Gerente e Coordenador. Sem DELETE e sem inativação (o schema não tem coluna para isso)."""

from fastapi import APIRouter, Depends, Path, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auditoria
from app.crud import Paginacao, commit_ou_conflito, http_404, http_409, paginar
from app.database import get_db
from app.deps import get_current_user, require_perfis
from app.models import ID_MAXIMO, PerfilNome, SetorPlanta, Usuario
from app.respostas import respostas
from app.schemas import Pagina, SetorCreate, SetorOut, SetorUpdate

router = APIRouter(prefix="/setores", tags=["setores"])

_escrita = require_perfis(PerfilNome.GERENTE, PerfilNome.COORDENADOR)

NOME_DUPLICADO = "Já existe um setor com este nome."


def _out(s: SetorPlanta) -> SetorOut:
    return SetorOut(id=s.id_setor, nome_setor=s.nome_setor, descricao_setor=s.descricao_setor)


def _nome_em_uso(db: Session, nome: str, ignorar_id: int | None = None) -> bool:
    stmt = select(SetorPlanta.id_setor).where(SetorPlanta.nome_setor == nome)
    if ignorar_id is not None:
        stmt = stmt.where(SetorPlanta.id_setor != ignorar_id)
    return db.scalar(stmt) is not None


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SetorOut,
    summary="Cadastra setor",
    description="Gerente e Coordenador. Nome único (409).",
    responses=respostas(401, 403, 409, 413),
)
def criar_setor(
    body: SetorCreate,
    request: Request,
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_escrita),
) -> SetorOut:
    def _registrar(resultado: str, alvo_id: int | None = None) -> None:
        auditoria.registrar(request, autor, "setor.criar", "setor", alvo_id, resultado)

    if _nome_em_uso(db, body.nome_setor):
        _registrar("conflito")
        raise http_409(NOME_DUPLICADO)
    setor = SetorPlanta(nome_setor=body.nome_setor, descricao_setor=body.descricao_setor)
    db.add(setor)
    if not commit_ou_conflito(db):
        _registrar("conflito")
        raise http_409(NOME_DUPLICADO)
    _registrar("sucesso", setor.id_setor)
    return _out(setor)


@router.get(
    "",
    response_model=Pagina[SetorOut],
    summary="Lista setores",
    description="Qualquer usuário autenticado. Paginado.",
    responses=respostas(401),
)
def listar_setores(
    pag: Paginacao = Depends(),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
) -> dict:
    return paginar(db, select(SetorPlanta).order_by(SetorPlanta.id_setor), pag, _out)


@router.get(
    "/{id_setor}",
    response_model=SetorOut,
    summary="Consulta setor",
    description="Qualquer usuário autenticado.",
    responses=respostas(401, 404),
)
def obter_setor(
    id_setor: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
) -> SetorOut:
    setor = db.get(SetorPlanta, id_setor)
    if setor is None:
        raise http_404()
    return _out(setor)


@router.patch(
    "/{id_setor}",
    response_model=SetorOut,
    summary="Atualiza setor",
    description="Gerente e Coordenador. Sem DELETE nem inativação (o schema não tem coluna para isso).",
    responses=respostas(401, 403, 404, 409, 413),
)
def atualizar_setor(
    body: SetorUpdate,
    request: Request,
    id_setor: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_escrita),
) -> SetorOut:
    dados = body.model_dump(exclude_unset=True)

    def _registrar(resultado: str) -> None:
        auditoria.registrar(
            request, autor, "setor.atualizar", "setor", id_setor, resultado, campos=list(dados)
        )

    setor = db.get(SetorPlanta, id_setor)
    if setor is None:
        _registrar("nao_encontrado")
        raise http_404()
    if "nome_setor" in dados and _nome_em_uso(db, dados["nome_setor"], ignorar_id=id_setor):
        _registrar("conflito")
        raise http_409(NOME_DUPLICADO)
    for campo, valor in dados.items():
        setattr(setor, campo, valor)
    if not commit_ou_conflito(db):
        _registrar("conflito")
        raise http_409(NOME_DUPLICADO)
    _registrar("sucesso")
    return _out(setor)
