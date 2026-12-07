"""Relógio injetável: as rotas recebem a data de hoje por Depends(hoje); os testes trocam
por uma data fixa com app.dependency_overrides[hoje].

PROPOSTA: hoje no fuso de Brasília (UTC-3 fixo; o Brasil não tem horário de verão desde
2019), para o servidor em UTC não virar o dia às 21h. Evita depender do pacote tzdata."""

from datetime import date, datetime, timedelta, timezone

FUSO_BRASILIA = timezone(timedelta(hours=-3))


def hoje() -> date:
    return datetime.now(FUSO_BRASILIA).date()
