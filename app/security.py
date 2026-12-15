"""Hash de senha (bcrypt) e emissão/validação de JWT (PyJWT)."""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import JWT_ALGORITHM, get_jwt_expire_minutes, get_jwt_secret_key


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, senha_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), senha_hash.encode("ascii"))
    except ValueError:
        # Senha > 72 bytes ou hash fora do formato bcrypt (ex.: SHA-256 legado): credencial
        # inválida. O bcrypt recusa esses casos sem calcular nada; o hash fictício abaixo
        # mantém o custo, para o tempo de resposta não revelar o usuário.
        _gastar_um_bcrypt()
        return False


# Hash fixo usado quando o e-mail não existe, para o tempo de resposta não revelar isso.
_DUMMY_HASH = hash_password("senha-inexistente-apenas-para-tempo-constante")


def _gastar_um_bcrypt() -> None:
    bcrypt.checkpw(b"senha-ficticia", _DUMMY_HASH.encode("ascii"))


def verify_dummy_password(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def create_access_token(user_id: int, perfil: str) -> tuple[str, int]:
    """Retorna (token, expires_in em segundos)."""
    expires_in = get_jwt_expire_minutes() * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "perfil": perfil,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, get_jwt_secret_key(), algorithm=JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str) -> dict:
    """Levanta jwt.InvalidTokenError se o token for inválido ou estiver expirado."""
    return jwt.decode(
        token,
        get_jwt_secret_key(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
