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
