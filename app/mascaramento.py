"""Mascaramento de dados pessoais para logs e auditoria (T04-S3-A).

Função única para cada dado: e-mail (a***@dominio.com) e matrícula (G***1). As respostas
da API não passam por aqui: elas simplesmente não têm campos de senha/hash/segredo
(testado em tests/test_mascaramento.py)."""

MASCARA = "***"

# Nomes (ou pedaços de nomes) de campo que nunca podem sair numa resposta da API.
TRECHOS_SENSIVEIS = ("senha", "password", "hash", "secret", "segredo", "token", "database_url")


def mascarar_email(email: str | None) -> str:
    """'gerente@teste.local' -> 'g***@teste.local'. Formato inesperado -> '***'."""
    if not email:
        return MASCARA
    local, arroba, dominio = email.strip().partition("@")
    if not arroba or not local or not dominio:
        return MASCARA
    return f"{local[0]}{MASCARA}@{dominio}"


def mascarar_matricula(matricula: str | None) -> str:
    """'G001' -> 'G***1': só o primeiro e o último caractere. Até 2 caracteres -> '***'."""
    valor = (matricula or "").strip()
    if len(valor) <= 2:
        return MASCARA
    return f"{valor[0]}{MASCARA}{valor[-1]}"


def mascarar_login(identificador: str | None) -> str:
    """O campo login aceita e-mail ou matrícula: mascara conforme o caso."""
    valor = (identificador or "").strip()
    return mascarar_email(valor) if "@" in valor else mascarar_matricula(valor)


def chaves_sensiveis(dados, permitidas: frozenset[str] = frozenset(), caminho: str = "$") -> list[str]:
    """Caminhos de todas as chaves de 'dados' (dict/list aninhados) cujo nome contém um
    TRECHOS_SENSIVEIS, exceto as 'permitidas' (caminho completo, ex.: '$.access_token')."""
    achadas = []
    if isinstance(dados, dict):
        for chave, valor in dados.items():
            atual = f"{caminho}.{chave}"
            if atual not in permitidas and any(t in str(chave).lower() for t in TRECHOS_SENSIVEIS):
                achadas.append(atual)
            achadas += chaves_sensiveis(valor, permitidas, atual)
    elif isinstance(dados, list):
        for i, item in enumerate(dados):
            achadas += chaves_sensiveis(item, permitidas, f"{caminho}[{i}]")
    return achadas
