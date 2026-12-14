"""POST /auth/login por e-mail ou matrícula: devolve JWT.
Erro sempre 401 genérico (não revela se o e-mail/matrícula existe)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Usuario
from app.schemas import LoginRequest, TokenResponse, UserOut
from app.security import create_access_token, verify_dummy_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

_CREDENCIAIS_INVALIDAS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Login ou senha inválidos.",
    headers={"WWW-Authenticate": "Bearer"},
)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    identificador = body.login.strip()
    if "@" in identificador:
        filtro = Usuario.email_usuario == identificador.lower()
    else:
        filtro = Usuario.matricula == identificador
    user = db.scalar(select(Usuario).where(filtro))

    if user is None:
        verify_dummy_password(body.password)  # mesmo custo de bcrypt que um usuário existente
        raise _CREDENCIAIS_INVALIDAS
    if not verify_password(body.password, user.senha_hash) or not user.ativo:
        raise _CREDENCIAIS_INVALIDAS

    token, expires_in = create_access_token(user.id_usuario, user.perfil.nome_perfil)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut(
            id=user.id_usuario,
            name=user.nome_usuario,
            email=user.email_usuario,
            registration=user.matricula,
            profile_id=user.perfil_id,
            profile_name=user.perfil.nome_perfil,
        ),
    )
