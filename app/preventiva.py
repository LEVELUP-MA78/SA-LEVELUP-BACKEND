"""Regras de data do plano preventivo (RF05), sem banco: próxima data, status calculado e
expansão do calendário.

Passo de cada frequência: Semanal +7 dias, Quinzenal +14 dias, Mensal +1 mês, Semestral
+6 meses, Anual +1 ano. Em meses, o dia é ajustado ao fim do mês quando não existe
(31/01 + 1 mês = 28/02 ou 29/02 em ano bissexto)."""

import calendar
from collections.abc import Iterator
from datetime import date, timedelta

PASSO_DIAS = {"Semanal": 7, "Quinzenal": 14}
PASSO_MESES = {"Mensal": 1, "Semestral": 6, "Anual": 12}

# Planos com status gravado 'Concluída' estão encerrados (PROPOSTA): saem do calendário.
STATUS_ENCERRADO = "Concluída"


def somar_meses(d: date, meses: int) -> date:
    indice = d.year * 12 + (d.month - 1) + meses
    ano, mes = divmod(indice, 12)
    mes += 1
    return date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))


def avancar(d: date, frequencia: str, vezes: int = 1) -> date:
    """d avançada 'vezes' passos da frequência, sempre calculada a partir de d (sem
    acumular o ajuste de fim de mês entre os passos)."""
    if frequencia in PASSO_DIAS:
        return d + timedelta(days=PASSO_DIAS[frequencia] * vezes)
    return somar_meses(d, PASSO_MESES[frequencia] * vezes)


def status_efetivo(status_gravado: str | None, data_proxima: date, hoje: date) -> str:
    """'Atrasada' é calculado: Agendada (ou NULL, o DEFAULT do schema) com data no passado."""
    status = status_gravado or "Agendada"
    if status == "Agendada" and data_proxima < hoje:
        return "Atrasada"
    return status


def ocorrencias(base: date, frequencia: str, inicio: date, fim: date) -> Iterator[tuple[int, date]]:
    """(k, data) das ocorrências base, base+1 passo, ... dentro de [inicio, fim].
    Nada antes de base (o calendário não projeta para trás)."""
    if base > fim:
        return
    if frequencia in PASSO_DIAS:
        passo = PASSO_DIAS[frequencia]
        k = max(0, -(-(inicio - base).days // passo))  # primeiro k com data >= inicio
    else:
        meses = (inicio.year - base.year) * 12 + (inicio.month - base.month)
        k = max(0, meses // PASSO_MESES[frequencia] - 1)  # um passo antes, por segurança
    while (d := avancar(base, frequencia, k)) <= fim:
        if d >= inicio:
            yield k, d
        k += 1
