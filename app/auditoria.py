"""Registro PROVISÓRIO de alterações críticas (RN-003) no log da aplicação, em JSON.

PONTO EM ABERTO: o schema não tem tabela de auditoria. O log da aplicação NÃO é imutável;
falta uma tabela logs_auditoria (append-only) decidida com o grupo.
Nunca registrar senha, senha_hash nem token: só ids, nomes de campo e o resultado.
"""

import json
import logging
from datetime import datetime, timezone

from fastapi import Request

logger = logging.getLogger("thaf.auditoria")
if not logger.handlers:
    # Sem isto o INFO seria descartado (nível padrão do root é WARNING). Uma linha JSON por evento.
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # não duplica se o root também tiver handler


def ip_da_requisicao(request: Request) -> str | None:
    # IP da conexão. Atrás de proxy seria o IP do proxy: X-Forwarded-For não é
    # considerado confiável sem configuração do deploy (ponto em aberto).
    return request.client.host if request.client else None


def registrar(
    request: Request,
    autor_id: int,
    acao: str,
    alvo: str,
    alvo_id: int | None,
    resultado: str,
    campos: list[str] | None = None,
) -> None:
    """acao ex.: usuario.criar; resultado ex.: sucesso, conflito, nao_encontrado, invalido."""
    evento = {
        "evento": "auditoria",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "autor_id": autor_id,
        "acao": acao,
        "alvo": alvo,
        "alvo_id": alvo_id,
        "ip": ip_da_requisicao(request),
        "resultado": resultado,
    }
    if campos is not None:
        # Só os NOMES dos campos alterados (ex.: "senha" indica redefinição, sem o valor).
        evento["campos"] = sorted(campos)
    logger.info(json.dumps(evento, ensure_ascii=False))
