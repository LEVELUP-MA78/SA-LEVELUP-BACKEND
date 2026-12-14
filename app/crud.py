"""Auxiliares comuns das rotas CRUD: paginação (page/page_size), 404/409/422, commit com 409
e validação do técnico responsável."""

from collections.abc import Callable

from fastapi import HTTPException, Query, status
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ID_MAXIMO, PerfilNome, Usuario

NAO_ENCONTRADO = "Recurso não encontrado."
DUPLICADO = "Já existe um registro com este valor."


class Paginacao:
    """Dependência: pag: Paginacao = Depends()."""

    def __init__(
        self,
        page: int = Query(1, ge=1, le=ID_MAXIMO, description="Página (começa em 1)"),
        page_size: int = Query(20, ge=1, le=100, description="Itens por página"),
    ):
        self.page = page
        self.page_size = page_size


def paginar(db: Session, stmt: Select, pag: Paginacao, converter: Callable) -> dict:
    """stmt já com filtros e ORDER BY; devolve o corpo PageMeta + items."""
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    linhas = db.scalars(stmt.limit(pag.page_size).offset((pag.page - 1) * pag.page_size)).all()
    return {
        "page": pag.page,
        "page_size": pag.page_size,
        "total": total,
        "items": [converter(linha) for linha in linhas],
    }


def http_404(detail: str = NAO_ENCONTRADO) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def http_409(detail: str = DUPLICADO) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def commit_ou_conflito(db: Session) -> bool:
    """Commit; em violação de UNIQUE/FK que escapou da checagem prévia (corrida entre
    requisições, ou colação case-insensitive do MySQL) faz rollback e devolve False."""
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def http_422(campo: str, msg: str) -> HTTPException:
    """422 no mesmo formato da validação do FastAPI (ValidationErrorBody do OpenAPI)."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=[{"loc": ["body", campo], "msg": msg, "type": "value_error"}],
    )


def validar_tecnico(db: Session, usuario_id: int, campo: str) -> Usuario:
    """Responsável por SS/PMP: usuário existente (404), ativo e com perfil Técnico (422)."""
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise http_404("Técnico não encontrado.")
    if not usuario.ativo or usuario.perfil.nome_perfil != PerfilNome.TECNICO.value:
        raise http_422(campo, "O responsável deve ser um usuário ativo com perfil Técnico.")
    return usuario
