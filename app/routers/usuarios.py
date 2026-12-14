"""Usuários (RF06-RF09), só perfil Gerente. Inativação = PATCH ativo=false: NÃO existe DELETE,
porque apagar um usuário apagaria em cascata as solicitações dele (solicitante_id ON DELETE CASCADE)."""

from fastapi import APIRouter, Depends, Path, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import auditoria
from app.crud import Paginacao, commit_ou_conflito, http_404, http_409, paginar
from app.database import get_db
from app.deps import require_perfis
from app.models import ID_MAXIMO, Perfil, PerfilNome, Usuario
from app.respostas import respostas
from app.schemas import Pagina, UsuarioCreate, UsuarioOut, UsuarioUpdate
from app.security import hash_password

router = APIRouter(prefix="/usuarios", tags=["usuarios"])

_so_gerente = require_perfis(PerfilNome.GERENTE)

PERFIL_NAO_ENCONTRADO = "Perfil não encontrado."


def _duplicidade(db: Session, *, matricula: str | None = None, email: str | None = None, ignorar_id: int | None = None) -> str | None:
    """Mensagem de 409 se matrícula ou e-mail já estiverem em uso por outro usuário."""
    condicoes = []
    if matricula is not None:
        condicoes.append(Usuario.matricula == matricula)
    if email is not None:
        condicoes.append(Usuario.email_usuario == email)
    stmt = select(Usuario).where(or_(*condicoes))
    if ignorar_id is not None:
        stmt = stmt.where(Usuario.id_usuario != ignorar_id)
    existente = db.scalars(stmt).first()
    if existente is None:
        return None
    if matricula is not None and existente.matricula == matricula:
        return "Já existe um usuário com esta matrícula."
    return "Já existe um usuário com este e-mail."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UsuarioOut,
    summary="Cadastra usuário",
    description="Só Gerente. A senha é gravada com bcrypt e nunca sai da API. Matrícula e e-mail são únicos (409).",
    responses=respostas(401, 403, 404, 409, 413),
)
def criar_usuario(
    body: UsuarioCreate,
    request: Request,
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_so_gerente),
) -> UsuarioOut:
    def _registrar(resultado: str, alvo_id: int | None = None) -> None:
        auditoria.registrar(request, autor, "usuario.criar", "usuario", alvo_id, resultado)

    if db.get(Perfil, body.perfil_id) is None:
        _registrar("nao_encontrado")
        raise http_404(PERFIL_NAO_ENCONTRADO)
    if detalhe := _duplicidade(db, matricula=body.matricula, email=body.email_usuario):
        _registrar("conflito")
        raise http_409(detalhe)

    usuario = Usuario(
        perfil_id=body.perfil_id,
        matricula=body.matricula,
        nome_usuario=body.nome_usuario,
        cargo=body.cargo,
        turno=body.turno,
        email_usuario=body.email_usuario,
        senha_hash=hash_password(body.senha),
        ativo=True,
    )
    db.add(usuario)
    if not commit_ou_conflito(db):
        _registrar("conflito")
        raise http_409()
    db.refresh(usuario)
    _registrar("sucesso", usuario.id_usuario)
    return UsuarioOut.de(usuario)


@router.get(
    "",
    response_model=Pagina[UsuarioOut],
    summary="Lista usuários",
    description="Só Gerente. Paginado; filtros por ativo, perfil e busca textual q (nome, e-mail ou matrícula).",
    responses=respostas(401, 403),
)
def listar_usuarios(
    pag: Paginacao = Depends(),
    ativo: bool | None = Query(None, description="Sem o filtro, lista todos. ativo NULL no banco conta como inativo."),
    perfil_id: int | None = Query(None, ge=1, le=ID_MAXIMO),
    q: str | None = Query(
        None,
        min_length=1,
        max_length=100,
        description="Busca por nome, e-mail ou matrícula: contém o texto, sem diferenciar maiúsculas. % e _ valem como texto literal.",
    ),
    db: Session = Depends(get_db),
    _: Usuario = Depends(_so_gerente),
) -> dict:
    stmt = select(Usuario).order_by(Usuario.id_usuario)
    if q is not None:
        # T04-S3-B (lacuna a5, campos do contrato inicial 0.2.0): LIKE parametrizado; autoescape faz % e _ do usuário serem
        # literais (não viram curinga). O valor nunca entra no SQL como texto.
        stmt = stmt.where(
            or_(
                Usuario.nome_usuario.icontains(q, autoescape=True),
                Usuario.email_usuario.icontains(q, autoescape=True),
                Usuario.matricula.icontains(q, autoescape=True),
            )
        )
    if ativo is True:
        stmt = stmt.where(Usuario.ativo.is_(True))
    elif ativo is False:
        stmt = stmt.where(Usuario.ativo.is_not(True))  # false ou NULL
    if perfil_id is not None:
        stmt = stmt.where(Usuario.perfil_id == perfil_id)
    return paginar(db, stmt, pag, UsuarioOut.de)


@router.get(
    "/{id_usuario}",
    response_model=UsuarioOut,
    summary="Consulta usuário",
    description="Só Gerente. Dados cadastrais do usuário (nunca a senha nem o hash).",
    responses=respostas(401, 403, 404),
)
def obter_usuario(
    id_usuario: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    _: Usuario = Depends(_so_gerente),
) -> UsuarioOut:
    usuario = db.get(Usuario, id_usuario)
    if usuario is None:
        raise http_404()
    return UsuarioOut.de(usuario)


@router.patch(
    "/{id_usuario}",
    response_model=UsuarioOut,
    summary="Atualiza, redefine senha ou inativa usuário",
    description="Só Gerente. ativo=false inativa (não existe DELETE); o token do usuário inativado deixa de valer na hora. Um Gerente não inativa a si mesmo (409).",
    responses=respostas(401, 403, 404, 409, 413),
)
def atualizar_usuario(
    body: UsuarioUpdate,
    request: Request,
    id_usuario: int = Path(ge=1, le=ID_MAXIMO),
    db: Session = Depends(get_db),
    autor: Usuario = Depends(_so_gerente),
) -> UsuarioOut:
    dados = body.model_dump(exclude_unset=True)
    campos = list(dados)  # só os nomes; "senha" aparece como campo, nunca o valor
    acao = "usuario.inativar" if dados.get("ativo") is False else "usuario.atualizar"

    def _registrar(resultado: str) -> None:
        auditoria.registrar(request, autor, acao, "usuario", id_usuario, resultado, campos=campos)

    usuario = db.get(Usuario, id_usuario)
    if usuario is None:
        _registrar("nao_encontrado")
        raise http_404()
    if dados.get("ativo") is False and usuario.id_usuario == autor.id_usuario:
        _registrar("conflito")
        raise http_409("Um Gerente não pode inativar a si mesmo.")
    if "perfil_id" in dados and db.get(Perfil, dados["perfil_id"]) is None:
        _registrar("nao_encontrado")
        raise http_404(PERFIL_NAO_ENCONTRADO)
    if "email_usuario" in dados and (
        detalhe := _duplicidade(db, email=dados["email_usuario"], ignorar_id=usuario.id_usuario)
    ):
        _registrar("conflito")
        raise http_409(detalhe)

    if (senha := dados.pop("senha", None)) is not None:
        usuario.senha_hash = hash_password(senha)  # redefinição de senha (RF09)
    for campo, valor in dados.items():
        setattr(usuario, campo, valor)
    if not commit_ou_conflito(db):
        _registrar("conflito")
        raise http_409()
    db.refresh(usuario)
    _registrar("sucesso")
    return UsuarioOut.de(usuario)
