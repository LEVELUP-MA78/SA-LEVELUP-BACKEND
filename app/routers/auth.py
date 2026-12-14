"""POST /auth/login por e-mail ou matrícula: devolve JWT.
Erro sempre 401 genérico (não revela se o e-mail/matrícula existe). Falhas repetidas do
mesmo login e IP recebem 429 por um tempo (app/limite_login.py)."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auditoria
from app.database import get_db
from app.limite_login import LimitadorLogin, chave_login, obter_limitador
from app.models import Usuario
from app.respostas import respostas
from app.schemas import LoginRequest, TokenResponse, UserOut
from app.security import create_access_token, verify_dummy_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

_CREDENCIAIS_INVALIDAS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Login ou senha inválidos.",
    headers={"WWW-Authenticate": "Bearer"},
)
MUITAS_TENTATIVAS = "Muitas tentativas de login. Tente novamente mais tarde."


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login por e-mail ou matrícula",
    description="Rota pública. Devolve um JWT (Bearer, HS256) com expiração curta. Qualquer falha de credencial responde 401 com a mesma mensagem (não revela se o login existe). Depois de LOGIN_MAX_FALHAS falhas do mesmo login e IP em LOGIN_JANELA_SEGUNDOS, responde 429 com Retry-After.",
    responses=respostas(401, 413, 429),
)
def login(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    limitador: LimitadorLogin = Depends(obter_limitador),
) -> TokenResponse:
    identificador = body.login.strip()
    chave = chave_login(identificador, auditoria.ip_da_requisicao(request))

    def registrar(resultado: str, user: Usuario | None = None) -> None:
        # Resultado detalhado só no log interno; a resposta continua genérica.
        auditoria.registrar(
            request, user, "auth.login", "usuario", user.id_usuario if user else None, resultado, login=identificador
        )

    # Antes de consultar o banco: bloqueado não testa senha (nem a certa).
    if (espera := limitador.segundos_para_liberar(chave)) is not None:
        registrar("bloqueado")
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
        registrar("usuario_inexistente")
        raise _CREDENCIAIS_INVALIDAS
    senha_ok = verify_password(body.password, user.senha_hash)
    if not senha_ok or not user.ativo:
        limitador.registrar_falha(chave)
        registrar("senha_invalida" if not senha_ok else "usuario_inativo", user)
        raise _CREDENCIAIS_INVALIDAS

    limitador.limpar(chave)
    registrar("sucesso", user)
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
