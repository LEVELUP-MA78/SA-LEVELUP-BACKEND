"""Auxiliares comuns das rotas CRUD: paginação (page/page_size), 404 e commit com 409."""

from collections.abc import Callable

from fastapi import HTTPException, Query, status
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

NAO_ENCONTRADO = "Recurso não encontrado."
DUPLICADO = "Já existe um registro com este valor."


class Paginacao:
    """Dependência: pag: Paginacao = Depends()."""

    def __init__(
        self,
        page: int = Query(1, ge=1, description="Página (começa em 1)"),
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
