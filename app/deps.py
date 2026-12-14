"""Dependências de autenticação (JWT) e autorização por perfil (RBAC básico)."""

from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app import auditoria
from app.database import get_db
from app.models import PerfilNome, Usuario
from app.security import decode_access_token

# auto_error=False: sem token devolvemos 401 (e não 403) de forma explícita.
# scheme_name igual ao do contrato inicial (docs/openapi-inicial.yaml).
_bearer = HTTPBearer(
    auto_error=False,
    scheme_name="bearerAuth",
    bearerFormat="JWT",
    description="JWT devolvido por POST /auth/login, no cabeçalho Authorization: Bearer <token>.",
)

_NAO_AUTENTICADO = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Não autenticado.",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Usuario:
    if credentials is None:
        raise _NAO_AUTENTICADO
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise _NAO_AUTENTICADO
    user = db.get(Usuario, user_id)
    # Usuário removido ou inativado depois da emissão do token: token deixa de valer.
    if user is None or not user.ativo:
        raise _NAO_AUTENTICADO
    auditoria.marcar_autor(request, user)  # quem, para o registro de reserva das escritas
    return user


def require_perfis(*perfis: PerfilNome) -> Callable[..., Usuario]:
    """Uso: Depends(require_perfis(PerfilNome.GERENTE, ...)).
    O perfil vem do banco (perfis.nome_perfil), não do token."""
    permitidos = {p.value for p in perfis}

    def _checker(user: Usuario = Depends(get_current_user)) -> Usuario:
        if user.perfil.nome_perfil not in permitidos:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Perfil sem permissão para esta operação.",
            )
        return user

    return _checker
