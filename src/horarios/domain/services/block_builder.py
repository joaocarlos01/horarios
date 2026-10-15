"""Construção de blocos de horas (``TeachingBlock``) a partir da configuração de uma disciplina.

Aplica as regras institucionais ao criar um bloco:
- **audiência por tipo:** T/TP são de **ano** (todos os turnos juntos); P/PL são **por turno**;
- **PL exige laboratório** (feature ``laboratorio``);
- **durações das sessões:** vindas dos dados (desdobramento explícito) ou, por omissão, do
  empacotamento em sessões mínimas de 1h–2h30 (:func:`pack_sessions`).

Função pura — o importador (camada de dados) fornece as turmas do ano / do turno e chama isto.
"""

from __future__ import annotations

from horarios.domain.model import TeachingBlock
from horarios.domain.services.session_packing import pack_sessions

_YEAR_LEVEL = frozenset({"T", "TP"})
_LAB_FEATURE = "laboratorio"


def block_audience(
    kind: str, year_group_ids: tuple[str, ...], turno_group_id: str | None
) -> tuple[str, ...]:
    """Turmas (audiência) de um bloco: T/TP → todos os turnos do ano; P/PL → o turno."""
    if kind in _YEAR_LEVEL:
        return year_group_ids
    if turno_group_id is not None:
        return (turno_group_id,)
    return year_group_ids  # P/PL sem turno definido → recai no ano


def build_block(
    kind: str,
    instructor_id: str | None,
    total_minutes: int,
    *,
    year_group_ids: tuple[str, ...],
    turno_group_id: str | None = None,
    online: bool = False,
    session_minutes: tuple[int, ...] | None = None,
    extra_features: frozenset[str] = frozenset(),
) -> TeachingBlock:
    """Cria um ``TeachingBlock`` aplicando as regras de audiência, features e desdobramento.

    ``session_minutes`` — se dado (desdobramento explícito nos dados), é usado tal e qual; caso
    contrário, empacota ``total_minutes`` em sessões mínimas de 1h–2h30.
    """
    sessions = session_minutes if session_minutes is not None else pack_sessions(total_minutes)
    features = extra_features
    if kind == "PL":
        features = features | frozenset({_LAB_FEATURE})
    return TeachingBlock(
        kind=kind,
        instructor_id=instructor_id,
        session_minutes=sessions,
        group_ids=block_audience(kind, year_group_ids, turno_group_id),
        online=online,
        required_features=features,
    )
