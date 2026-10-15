"""Desdobramento de blocos em turnos (Fase 2) — partição consistente do ano.

Um ano (coorte) tem uma única turma de identidade (ex.: ``INF2``). Quando um bloco precisa de
turnos, a coorte é partida em subgrupos **consistentes** ``INF2§1 … INF2§N``: o turno ``k`` é
sempre o mesmo conjunto de alunos em todas as disciplinas que se desdobram. Assim:

- um **bloco comum** tem a coorte inteira como audiência → expande-se para todos os subgrupos,
  pelo que colide (H2) com qualquer turno;
- um **bloco desdobrado** (``num_turnos=N``, com um docente por turno) dá origem a ``N`` blocos-turno,
  cada um com audiência ``{INF2§k}`` e o seu docente — turnos de letras diferentes são disjuntos e
  podem decorrer em paralelo; o mesmo docente em dois turnos é separado no tempo por H1.

Funções puras (sem BD): o adapter de persistência usa-as ao montar o ``Problem``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from horarios.domain.model.courses import TeachingBlock

TURNO_SEP = "§"


def turno_group_id(cohort_code: str, k: int) -> str:
    """Id do subgrupo do turno ``k`` (1-indexado) da coorte ``cohort_code``."""
    return f"{cohort_code}{TURNO_SEP}{k}"


def turno_group_ids(cohort_code: str, num_turnos: int) -> tuple[str, ...]:
    """Ids dos subgrupos da coorte, do turno 1 ao ``num_turnos``."""
    return tuple(turno_group_id(cohort_code, k) for k in range(1, num_turnos + 1))


def split_block(
    block: TeachingBlock, cohort_code: str, instructors: Sequence[str | None]
) -> tuple[TeachingBlock, ...]:
    """Expande um bloco em ``len(instructors)`` blocos-turno (um por turno).

    Cada turno fica com o seu docente (``instructors[k]``, podendo ser ``None`` = a contratar), a
    audiência ``{cohort§(k+1)}`` e ``num_turnos`` igual ao total — para a capacidade ser dividida.
    Com 0 ou 1 docente, não há desdobramento e o bloco é devolvido tal e qual.
    """
    n = len(instructors)
    if n <= 1:
        return (block,)
    return tuple(
        block.model_copy(
            update={
                "instructor_id": instructors[k],
                "group_ids": (turno_group_id(cohort_code, k + 1),),
                "num_turnos": n,
            }
        )
        for k in range(n)
    )


def expand_common_audience(
    group_ids: Sequence[str], subgroups_by_cohort: Mapping[str, Sequence[str]]
) -> tuple[str, ...]:
    """Substitui cada coorte com turnos pela sua partição em subgrupos (aposenta a coorte inteira).

    As coortes sem turnos ficam como estão. Preserva a ordem e remove duplicados.
    """
    out: list[str] = []
    for gid in group_ids:
        subs = subgroups_by_cohort.get(gid)
        out.extend(subs if subs else [gid])
    return tuple(dict.fromkeys(out))
