"""Limite de tentativas de login em memória (sem dependência nova).

Chave = (conta, IP) quando o login digitado é de uma conta existente: e-mail e matrícula do
mesmo usuário contam JUNTOS (T04-S3-B, lacuna a1). Para login inexistente a chave é
(login em minúsculas, IP): ele também bloqueia depois de max_falhas falhas, então o 429 não
revela se a conta existe. Ao chegar a max_falhas falhas dentro da janela, novas tentativas
da chave recebem 429 com Retry-After (mesmo com a senha certa) até a falha mais antiga sair
da janela. Login bem-sucedido zera o contador da chave.

LIMITAÇÕES (documentadas em docs/T04-S3-A-revisao-seguranca.md):
- vale por processo: com vários workers/instâncias cada um conta separado;
- reinicia com o servidor;
- atrás de proxy o IP é o do proxy (X-Forwarded-For não é confiável sem configurar o deploy);
- quem troca de IP a cada tentativa não é barrado (o limite é por conta + IP)."""

import math
import threading
from collections.abc import Callable
from functools import lru_cache

from app.config import get_login_janela_segundos, get_login_max_falhas
from app.relogio import instante

Chave = tuple[str, str]


def chave_login(login: str, ip: str | None, id_usuario: int | None = None) -> Chave:
    """Com id_usuario (conta existente) a chave é a conta, qualquer que seja o identificador
    digitado. Os prefixos impedem que um login digitado colida com a chave de uma conta."""
    if id_usuario is not None:
        return (f"conta:{id_usuario}", ip or "")
    return (f"login:{login.strip().lower()}", ip or "")


class LimitadorLogin:
    # Acima disso, as chaves sem falha recente são descartadas (memória não cresce sem fim).
    MAX_CHAVES = 10_000

    def __init__(self, max_falhas: int, janela_segundos: int, relogio: Callable[[], float] = instante):
        self.max_falhas = max_falhas
        self.janela_segundos = janela_segundos
        self._relogio = relogio
        self._falhas: dict[Chave, list[float]] = {}
        self._trava = threading.Lock()  # rotas síncronas rodam em várias threads

    def _recentes(self, chave: Chave, agora: float) -> list[float]:
        recentes = [t for t in self._falhas.get(chave, ()) if agora - t < self.janela_segundos]
        if recentes:
            self._falhas[chave] = recentes
        else:
            self._falhas.pop(chave, None)
        return recentes

    def segundos_para_liberar(self, chave: Chave) -> int | None:
        """None se a chave pode tentar; senão, os segundos até poder (valor do Retry-After)."""
        with self._trava:
            agora = self._relogio()
            recentes = self._recentes(chave, agora)
            if len(recentes) < self.max_falhas:
                return None
            # Libera quando sobram max_falhas - 1 falhas dentro da janela.
            liberacao = recentes[-self.max_falhas] + self.janela_segundos
            return max(1, math.ceil(liberacao - agora))

    def registrar_falha(self, chave: Chave) -> None:
        with self._trava:
            agora = self._relogio()
            self._recentes(chave, agora)
            self._falhas.setdefault(chave, []).append(agora)
            if len(self._falhas) > self.MAX_CHAVES:
                for outra in list(self._falhas):
                    self._recentes(outra, agora)

    def limpar(self, chave: Chave) -> None:
        with self._trava:
            self._falhas.pop(chave, None)


@lru_cache
def obter_limitador() -> LimitadorLogin:
    """Dependência FastAPI: um limitador por processo, configurado pelo ambiente."""
    return LimitadorLogin(get_login_max_falhas(), get_login_janela_segundos())
