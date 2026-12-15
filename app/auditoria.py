"""Registro PROVISÓRIO de alterações críticas (RN-003) no log da aplicação, em JSON.

PONTO EM ABERTO: o schema não tem tabela de auditoria. O log da aplicação NÃO é imutável;
falta uma tabela logs_auditoria (append-only) decidida com o grupo (proposta de DDL em
docs/T04-S3-A-revisao-seguranca.md, NÃO executada).

Cada evento: quem (autor_id e autor_perfil), ação, alvo (entidade), alvo_id, timestamp UTC,
IP e resultado. Nunca registrar senha, senha_hash, token, corpo da requisição nem dado
pessoal em claro: só ids, NOMES de campo e o login mascarado (app/mascaramento.py).

Duas camadas:
1) as rotas chamam registrar() com a ação de negócio (usuario.criar, auth.login...);
2) MiddlewareAuditoria registra toda escrita (POST/PUT/PATCH/DELETE) que terminou SEM
   registro da rota: as recusadas antes de a rota rodar (401, 403 do RBAC, 413, 422) e os
   erros 500. Assim nenhuma escrita passa sem deixar rastro."""

import json
import logging
from datetime import datetime, timezone

from fastapi import Request

from app.mascaramento import mascarar_login
from app.models import ID_MAXIMO, Usuario

logger = logging.getLogger("thaf.auditoria")
if not logger.handlers:
    # Sem isto o INFO seria descartado (nível padrão do root é WARNING). Uma linha JSON por evento.
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # não duplica se o root também tiver handler

METODOS_ESCRITA = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# Chave no scope ASGI de um dicionário compartilhado entre o middleware e a rota.
_CONTEXTO = "thaf.auditoria"

RESULTADO_POR_STATUS = {
    401: "nao_autenticado",
    403: "proibido",
    404: "nao_encontrado",
    405: "metodo_nao_permitido",
    409: "conflito",
    413: "corpo_grande",
    422: "invalido",
    429: "bloqueado",
}


def ip_da_requisicao(request: Request) -> str | None:
    # IP da conexão. Atrás de proxy seria o IP do proxy: X-Forwarded-For não é
    # considerado confiável sem configuração do deploy (ponto em aberto).
    return request.client.host if request.client else None


def _contexto(scope) -> dict | None:
    return scope.get(_CONTEXTO)


def marcar_autor(request: Request, user: Usuario) -> None:
    """Chamado na autenticação: o registro de reserva do middleware sabe quem foi."""
    if (ctx := _contexto(request.scope)) is not None:
        ctx["autor_id"] = user.id_usuario
        ctx["autor_perfil"] = user.perfil.nome_perfil


def _emitir(evento: dict) -> None:
    logger.info(json.dumps(evento, ensure_ascii=False))


def registrar(
    request: Request,
    autor: Usuario | None,
    acao: str,
    alvo: str,
    alvo_id: int | None,
    resultado: str,
    campos: list[str] | None = None,
    login: str | None = None,
) -> None:
    """acao ex.: usuario.criar; resultado ex.: sucesso, conflito, nao_encontrado, invalido.
    login: identificador digitado no login (gravado MASCARADO)."""
    evento = {
        "evento": "auditoria",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "autor_id": autor.id_usuario if autor else None,
        "autor_perfil": autor.perfil.nome_perfil if autor else None,
        "acao": acao,
        "alvo": alvo,
        "alvo_id": alvo_id,
        "ip": ip_da_requisicao(request),
        "resultado": resultado,
    }
    if campos is not None:
        # Só os NOMES dos campos alterados (ex.: "senha" indica redefinição, sem o valor).
        evento["campos"] = sorted(campos)
    if login is not None:
        evento["login"] = mascarar_login(login)
    _emitir(evento)
    if (ctx := _contexto(request.scope)) is not None:
        ctx["registrado"] = True


# Registro de reserva (T04-S3-B, lacuna a3): o recurso do 1º segmento do caminho vira a
# MESMA entidade que as rotas usam em registrar(), e o id do 2º segmento vira alvo_id. O
# caminho completo continua em "rota". Ex.: POST /solicitacoes-servico/5/validar ->
# alvo=solicitacao_servico, alvo_id=5 (a entidade sobre a qual a escrita foi tentada).
# Recurso novo sem entrada aqui: tests/test_auditoria_cobertura.py falha.
ENTIDADE_POR_RECURSO = {
    "health": "health",
    "auth": "usuario",
    "usuarios": "usuario",
    "tecnicos": "usuario",
    "perfis": "perfil",
    "setores": "setor",
    "reservatorios": "reservatorio",
    "solicitacoes-servico": "solicitacao_servico",
    "ordens-servico": "ordem_servico",
    "preventivas": "preventiva",
    "exemplo": "exemplo",
}
ENTIDADE_DESCONHECIDA = "desconhecida"


def entidade_do_caminho(caminho: str) -> tuple[str, int | None]:
    """(entidade, id) a partir do caminho HTTP, sem depender da rota ter casado (404/405
    também chegam aqui). Id fora de 1..INT máximo ou não numérico: None."""
    partes = [p for p in caminho.split("/") if p]
    entidade = ENTIDADE_POR_RECURSO.get(partes[0], ENTIDADE_DESCONHECIDA) if partes else ENTIDADE_DESCONHECIDA
    alvo_id = None
    if len(partes) > 1 and partes[1].isascii() and partes[1].isdigit() and 1 <= int(partes[1]) <= ID_MAXIMO:
        alvo_id = int(partes[1])
    return entidade, alvo_id


def resultado_do_status(status_http: int) -> str:
    if status_http >= 500:
        return "erro"
    if 200 <= status_http < 300:
        return "sucesso"
    return RESULTADO_POR_STATUS.get(status_http, f"http_{status_http}")


class MiddlewareAuditoria:
    """ASGI puro (não BaseHTTPMiddleware): o scope é o mesmo objeto que a rota recebe."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in METODOS_ESCRITA:
            await self.app(scope, receive, send)
            return
        ctx = {"registrado": False, "autor_id": None, "autor_perfil": None}
        scope[_CONTEXTO] = ctx
        status_http = 500  # se a rota levantar exceção, nenhuma resposta começou

        async def _send(mensagem):
            nonlocal status_http
            if mensagem["type"] == "http.response.start":
                status_http = mensagem["status"]
            await send(mensagem)

        try:
            await self.app(scope, receive, _send)
        finally:
            if not ctx["registrado"]:
                client = scope.get("client")
                entidade, alvo_id = entidade_do_caminho(scope["path"])
                _emitir(
                    {
                        "evento": "auditoria",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "autor_id": ctx["autor_id"],
                        "autor_perfil": ctx["autor_perfil"],
                        # Sem registro da rota: rejeitada antes dela, ou rota sem auditoria.
                        "acao": "requisicao.rejeitada" if status_http >= 400 else "requisicao.sem_registro",
                        "alvo": entidade,
                        "alvo_id": alvo_id,
                        "rota": f"{scope['method']} {scope['path']}",  # só o caminho (ids), sem query nem corpo
                        "ip": client[0] if client else None,
                        "resultado": resultado_do_status(status_http),
                        "status_http": status_http,
                    }
                )
