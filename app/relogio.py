"""Relógio injetável: as rotas recebem a data de hoje por Depends(hoje); os testes trocam
por uma data fixa com app.dependency_overrides[hoje].

PROPOSTA: hoje no fuso de Brasília (UTC-3 fixo; o Brasil não tem horário de verão desde
2019), para o servidor em UTC não virar o dia às 21h. Evita depender do pacote tzdata.

instante(): segundos monotônicos (não andam para trás se o relógio do sistema for
ajustado), usados para janelas de tempo como o limite de tentativas de login. Os testes
passam outro relógio ao limitador, sem sleep."""

import time
from datetime import date, datetime, timedelta, timezone

FUSO_BRASILIA = timezone(timedelta(hours=-3))


def hoje() -> date:
    return datetime.now(FUSO_BRASILIA).date()


def instante() -> float:
    return time.monotonic()
