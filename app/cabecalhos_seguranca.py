"""Cabeçalhos de segurança HTTP básicos em toda resposta (T04-S3-B, lacuna a6).

ASGI puro, sem dependência nova. Envolve a pilha INTEIRA de middlewares (ver
_AppComCabecalhos em app/main.py), então vale também para 401, 403, 404, 405, 413, 422,
429, 500 e para o preflight do CORS.

Não cobre (depende do deploy, ver docs/LACUNAS-T04.md): Strict-Transport-Security (só faz
sentido atrás de HTTPS) e Content-Security-Policy (a /docs carrega o Swagger UI de CDN)."""

from starlette.datastructures import Headers, MutableHeaders

CABECALHOS_SEGURANCA = {
    # O navegador não "adivinha" o tipo: JSON nunca é interpretado como HTML/script.
    "X-Content-Type-Options": "nosniff",
    # A API e a /docs não podem ser embutidas em iframe (clickjacking).
    "X-Frame-Options": "DENY",
    # A URL da API (com ids) não vaza no cabeçalho Referer para outros sites.
    "Referrer-Policy": "no-referrer",
}
# Respostas com token ou dado pessoal não ficam em cache (navegador, proxy).
SEM_CACHE = {"Cache-Control": "no-store"}


def precisa_sem_cache(scope) -> bool:
    """Rotas de autenticação (a resposta do login traz o token) e toda requisição com
    Authorization (a resposta traz dados de usuário logado)."""
    caminho = scope["path"]
    if caminho == "/auth" or caminho.startswith("/auth/"):
        return True
    return "authorization" in Headers(scope=scope)


class MiddlewareCabecalhosSeguranca:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        extras = CABECALHOS_SEGURANCA | (SEM_CACHE if precisa_sem_cache(scope) else {})

        async def _send(mensagem):
            if mensagem["type"] == "http.response.start":
                cabecalhos = MutableHeaders(scope=mensagem)
                for nome, valor in extras.items():
                    cabecalhos[nome] = valor  # sobrescreve: rota não enfraquece o cabeçalho
            await send(mensagem)

        await self.app(scope, receive, _send)
