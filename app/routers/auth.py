"""POST /auth/login por e-mail ou matrícula: devolve JWT.
Erro sempre 401 genérico (não revela se o e-mail/matrícula existe). Falhas repetidas do
mesmo login e IP recebem 429 por um tempo (app/limite_login.py)."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auditoria import ip_da_requisicao
from app.database import get_db
from app.limite_login import LimitadorLogin, chave_login, obter_limitador
from app.models import Usuario
from app.schemas import LoginRequest, TokenResponse, UserOut
from app.security import create_access_token, verify_dummy_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

_CREDENCIAIS_INVALIDAS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Login ou senha inválidos.",
    headers={"WWW-Authenticate": "Bearer"},
)
MUITAS_TENTATIVAS = "Muitas tentativas de login. Tente novamente mais tarde."


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    limitador: LimitadorLogin = Depends(obter_limitador),
) -> TokenResponse:
    identificador = body.login.strip()
    chave = chave_login(identificador, ip_da_requisicao(request))
    # Antes de consultar o banco: bloqueado não testa senha (nem a certa).
    if (espera := limitador.segundos_para_liberar(chave)) is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=MUITAS_TENTATIVAS,
            headers={"Retry-After": str(espera)},
        )

    if "@" in identificador:
        filtro = Usuario.email_usuario == identificador.lower()
    else:
        filtro = Usuario.matricula == identificador
    user = db.scalar(select(Usuario).where(filtro))

    if user is None:
        verify_dummy_password(body.password)  # mesmo custo de bcrypt que um usuário existente
        limitador.registrar_falha(chave)
        raise _CREDENCIAIS_INVALIDAS
    if not verify_password(body.password, user.senha_hash) or not user.ativo:
        limitador.registrar_falha(chave)
        raise _CREDENCIAIS_INVALIDAS

    limitador.limpar(chave)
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
