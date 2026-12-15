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


# Teto da expiração do token. Sem revogação nem refresh token (lacuna do grupo), um token
# vazado vale até expirar: acima de 60 minutos a API não sobe. Subir o teto é decisão do
# grupo junto com a do refresh token.
JWT_EXPIRE_MINUTES_PADRAO = 15
JWT_EXPIRE_MINUTES_MAXIMO = 60


def get_jwt_expire_minutes() -> int:
    return _inteiro_positivo("JWT_EXPIRE_MINUTES", JWT_EXPIRE_MINUTES_PADRAO, maximo=JWT_EXPIRE_MINUTES_MAXIMO)


# HS256 usa chave de 256 bits: menos de 32 bytes é fraca (RFC 7518, seção 3.2).
JWT_SECRET_MIN_BYTES = 32
# Valores de exemplo que aparecem em tutoriais/.env de modelo: nunca valem como chave.
_JWT_PLACEHOLDERS = ("changeme", "change-me", "change_me", "troque", "secret-key", "secret_key", "your-", "exemplo", "example")


def validar_jwt_secret_key(secret: str | None) -> None:
    """Falha (RuntimeError) com chave ausente, curta, repetitiva ou de exemplo. A mensagem
    nunca inclui a chave."""
    if not secret:
        raise RuntimeError("Variável de ambiente JWT_SECRET_KEY não definida.")
    if len(secret.encode("utf-8")) < JWT_SECRET_MIN_BYTES:
        raise RuntimeError(f"JWT_SECRET_KEY fraca: use pelo menos {JWT_SECRET_MIN_BYTES} bytes aleatórios.")
    if len(set(secret)) < 10 or any(p in secret.lower() for p in _JWT_PLACEHOLDERS):
        raise RuntimeError("JWT_SECRET_KEY fraca: parece um valor de exemplo. Gere uma chave aleatória.")


def _inteiro_positivo(nome: str, padrao: int, maximo: int | None = None) -> int:
    bruto = os.environ.get(nome, "").strip()
    if not bruto:
        return padrao
    try:
        valor = int(bruto)
    except ValueError:
        raise RuntimeError(f"{nome} deve ser um número inteiro.") from None
    if valor < 1:
        raise RuntimeError(f"{nome} deve ser maior que zero.")
    if maximo is not None and valor > maximo:
        raise RuntimeError(f"{nome} deve ser no máximo {maximo}.")
    return valor


# Limite de tentativas de login (por conta + IP; e-mail e matrícula juntos): passou de LOGIN_MAX_FALHAS falhas dentro
# de LOGIN_JANELA_SEGUNDOS, o login responde 429 até a falha mais antiga sair da janela.
LOGIN_MAX_FALHAS_PADRAO = 5
LOGIN_JANELA_SEGUNDOS_PADRAO = 300


def get_login_max_falhas() -> int:
    return _inteiro_positivo("LOGIN_MAX_FALHAS", LOGIN_MAX_FALHAS_PADRAO)


def get_login_janela_segundos() -> int:
    return _inteiro_positivo("LOGIN_JANELA_SEGUNDOS", LOGIN_JANELA_SEGUNDOS_PADRAO)


def get_cors_origens() -> list[str]:
    """CORS_ORIGENS: origens permitidas separadas por vírgula (ex.: http://localhost:5173).
    Vazio = sem CORS (só a mesma origem). '*' é recusado: o frontend é conhecido e a API não
    usa cookie (credenciais ficam desligadas)."""
    origens = [o.strip().rstrip("/") for o in os.environ.get("CORS_ORIGENS", "").split(",") if o.strip()]
    for origem in origens:
        if origem == "*":
            raise RuntimeError("CORS_ORIGENS não aceita '*': liste as origens do frontend.")
        if not origem.startswith(("http://", "https://")):
            raise RuntimeError("CORS_ORIGENS: cada origem deve começar com http:// ou https://.")
    return origens


def docs_habilitada() -> bool:
    """API_DOCS_HABILITADA (true/false, padrão true): /docs, /redoc e /openapi.json.
    Recomendado false fora do ambiente de desenvolvimento."""
    valor = os.environ.get("API_DOCS_HABILITADA", "true").strip().lower()
    if valor not in ("true", "false"):
        raise RuntimeError("API_DOCS_HABILITADA deve ser true ou false.")
    return valor == "true"


def validar_configuracao() -> None:
    """Chamado na inicialização da API: configuração insegura ou inválida impede a subida."""
    validar_jwt_secret_key(os.environ.get("JWT_SECRET_KEY"))
    get_jwt_expire_minutes()
    get_login_max_falhas()
    get_login_janela_segundos()
    get_cors_origens()
    docs_habilitada()
