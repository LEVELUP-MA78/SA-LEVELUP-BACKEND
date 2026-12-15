"""Respostas de erro documentadas no OpenAPI (T04-S3-A). Uso nas rotas:
@router.get(..., responses=respostas(401, 403, 404)). O 422 de validação o FastAPI já
documenta sozinho em toda rota com parâmetro ou corpo."""

from pydantic import BaseModel


class Erro(BaseModel):
    detail: str


_CATALOGO = {
    401: "Não autenticado: token ausente, malformado, expirado, com assinatura inválida ou de usuário inativo/removido.",
    403: "Perfil sem permissão para esta operação (o perfil é lido do banco a cada requisição).",
    404: "Recurso não encontrado (ou fora do que o perfil pode ver).",
    409: "Conflito: valor único já usado ou transição de estado inválida.",
    413: "Corpo da requisição acima de 1 MiB.",
    429: "Muitas tentativas de login com falha para esta conta e IP. Aguarde o tempo de Retry-After.",
}


def respostas(*codigos: int) -> dict[int | str, dict]:
    saida: dict[int | str, dict] = {}
    for codigo in codigos:
        item = {"model": Erro, "description": _CATALOGO[codigo]}
        if codigo == 429:
            item["headers"] = {
                "Retry-After": {"description": "Segundos até poder tentar de novo.", "schema": {"type": "integer"}}
            }
        saida[codigo] = item
    return saida
