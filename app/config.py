"""Configuração lida de variáveis de ambiente. Nenhum segredo tem valor padrão no código."""

import os

JWT_ALGORITHM = "HS256"


def get_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Variável de ambiente DATABASE_URL não definida.")
    return url


def get_db_ssl_ca() -> str:
    """Caminho do certificado CA do Aiven. Sem ele a conexão não é aberta (SSL obrigatório)."""
    path = os.environ.get("DB_SSL_CA")
    if not path:
        raise RuntimeError("Variável de ambiente DB_SSL_CA não definida: conexão sem SSL é recusada.")
    if not os.path.isfile(path):
        raise RuntimeError("DB_SSL_CA não aponta para um arquivo existente.")
    return path


def get_jwt_secret_key() -> str:
    secret = os.environ.get("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError("Variável de ambiente JWT_SECRET_KEY não definida.")
    return secret


def get_jwt_expire_minutes() -> int:
    return int(os.environ.get("JWT_EXPIRE_MINUTES", "15"))


def _inteiro_positivo(nome: str, padrao: int) -> int:
    bruto = os.environ.get(nome, "").strip()
    if not bruto:
        return padrao
    try:
        valor = int(bruto)
    except ValueError:
        raise RuntimeError(f"{nome} deve ser um número inteiro.") from None
    if valor < 1:
        raise RuntimeError(f"{nome} deve ser maior que zero.")
    return valor


# Limite de tentativas de login (por login + IP): passou de LOGIN_MAX_FALHAS falhas dentro
# de LOGIN_JANELA_SEGUNDOS, o login responde 429 até a falha mais antiga sair da janela.
LOGIN_MAX_FALHAS_PADRAO = 5
LOGIN_JANELA_SEGUNDOS_PADRAO = 300


def get_login_max_falhas() -> int:
    return _inteiro_positivo("LOGIN_MAX_FALHAS", LOGIN_MAX_FALHAS_PADRAO)


def get_login_janela_segundos() -> int:
    return _inteiro_positivo("LOGIN_JANELA_SEGUNDOS", LOGIN_JANELA_SEGUNDOS_PADRAO)
