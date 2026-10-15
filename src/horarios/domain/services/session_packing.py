"""Empacotamento de horas em sessões — a regra de desdobramento **por omissão**.

Converte o total de horas de um bloco (em minutos) na lista de durações das sessões, usando o
**menor número de sessões** possível, cada uma entre 1h e 2h30 (múltiplos de 30 min), preferindo
sessões maiores (enche 2h30 primeiro, recuando quando necessário para o resto ficar válido).

É a regra aplicada quando NÃO se desdobra explicitamente; quando se desdobra, as durações das
sessões vêm dos dados. Ex.: ``4h → (150, 90)``; ``3h → (120, 60)``; ``6h → (150, 150, 60)``.
"""

from __future__ import annotations

import math

MIN_SESSION = 60  # 1h
MAX_SESSION = 150  # 2h30
STEP = 30


def is_valid_session(minutes: int) -> bool:
    """Verdadeiro se a duração é uma sessão válida (1h–2h30, múltiplo de 30 min)."""
    return MIN_SESSION <= minutes <= MAX_SESSION and minutes % STEP == 0


def pack_sessions(total_minutes: int) -> tuple[int, ...]:
    """Divide ``total_minutes`` no menor nº de sessões de 1h–2h30 (múltiplos de 30 min).

    Usa ``ceil(total / 2h30)`` sessões e, em cada uma, escolhe a maior duração que deixa o resto
    ainda repartível em sessões de pelo menos 1h. Totais ≤ 0, abaixo de 1h ou não-múltiplos de 30
    são devolvidos como estão (a validação trata-os).
    """
    if total_minutes <= 0:
        return ()
    if total_minutes < MIN_SESSION or total_minutes % STEP != 0:
        return (total_minutes,)

    n = math.ceil(total_minutes / MAX_SESSION)
    sessions: list[int] = []
    remaining = total_minutes
    for i in range(n):
        sessions_after = n - i - 1
        duration = min(MAX_SESSION, remaining - MIN_SESSION * sessions_after)
        sessions.append(duration)
        remaining -= duration
    return tuple(sessions)
