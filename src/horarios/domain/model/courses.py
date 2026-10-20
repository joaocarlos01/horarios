"""Unidades curriculares (``Course``) e sessões a agendar (``Event``).

Um ``Course`` descreve uma disciplina de um curso/ano, com docente, turma(s) e uma **carga
semanal** (minutos). Sem blocos, o motor parte essa carga em sessões (1h–2h30); com blocos,
cada bloco define a sua carga e tipologia. Cada sessão dá origem a um ``Event`` — a unidade
atómica que o motor de otimização coloca num par (slot, sala).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from horarios.domain.model.time import TimeSlot


class TeachingBlock(BaseModel):
    """Bloco de horas de uma disciplina, de um dado tipo (T/TP/P/PL).

    Tem o seu **docente**, a lista de durações das sessões (min), a audiência (turmas), e se é
    online / que features de sala requer. Uma disciplina pode ter vários blocos (ex.: T por um
    docente, P por outro), cada um com o seu docente, duração e audiência.
    """

    model_config = ConfigDict(frozen=True)

    kind: str
    """Tipo de aula: ``T`` | ``TP`` | ``P`` | ``PL``."""
    instructor_id: str | None = None
    """Docente do bloco; ``None`` = a contratar (o bloco não impõe H1/H5)."""
    session_minutes: tuple[int, ...]
    """Duração de cada sessão do bloco, em minutos (uma entrada por sessão)."""
    group_ids: tuple[str, ...] = ()
    online: bool = False
    required_features: frozenset[str] = frozenset()
    num_turnos: int = Field(default=1, ge=1)
    """Fator de desdobramento do bloco em turnos. ``1`` = comum (ano inteiro); ``N`` = este bloco
    é um dos ``N`` turnos (a capacidade exigida é ``enrollment / N``). O desdobramento em blocos-turno
    concretos é feito no carregamento (ver ``domain.services.turnos``)."""


class Course(BaseModel):
    """Disciplina de um curso/ano, lecionada por um docente a uma ou mais turmas."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    programme: str
    """Curso a que pertence (ex.: ``WDM``, ``GE``, ``MIA``)."""
    year: int | None = None
    instructor_id: str | None = None
    """Docente da disciplina; ``None`` = a contratar (não impõe H1/H5). Um docente inativo é
    tratado da mesma forma pelo motor (ver ``Problem.event_instructor_id``)."""
    group_ids: tuple[str, ...]
    weekly_minutes: int = Field(default=60, gt=0)
    """Carga semanal da disciplina, em minutos. Sem blocos, o motor parte-a em sessões de
    1h–2h30 (menor número); com blocos, a carga vem dos blocos."""
    enrollment: int | None = Field(default=None, ge=0)
    """Nº de alunos inscritos na disciplina. Quando definido, determina a capacidade de sala
    exigida (``enrollment`` nas aulas comuns; ``enrollment / num_turnos`` nos turnos). ``None`` =
    recai no cálculo legado (soma das dimensões das turmas). ``0`` é permitido (cursos sem
    inscritos no benchmark CB-CTT)."""
    online: bool = False
    """Se ``True``, as sessões decorrem em sala virtual (não competem por salas físicas)."""
    required_features: frozenset[str] = frozenset()
    """Features que a sala tem de oferecer (ex.: ``laboratorio``)."""
    shift: str | None = None
    """Regime do curso (ex.: ``diurno``, ``pos_laboral``). Restringe a janela horária das aulas;
    ``None`` = sem restrição de regime."""
    saturday: bool = False
    """Se ``True``, as aulas podem ser ao sábado; caso contrário o sábado é proibido (H9)."""
    per_turno: bool = False
    """Se ``True``, a disciplina é desdobrada por turno (uma série de aulas por turno); caso
    contrário é comum ao ano inteiro. Só tem efeito sem blocos e com >1 turno."""
    blocks: tuple[TeachingBlock, ...] = ()
    """Blocos por tipologia (T/TP/P/PL). Vazio = disciplina homogénea: a carga semanal é partida
    em sessões de uma aula teórica presencial por omissão."""
    unavailability: frozenset[TimeSlot] = frozenset()
    """Slots em que a disciplina não pode ser dada (indisponibilidade por curso; usado no
    benchmark CB-CTT). Vazio por omissão — as instâncias ESGTS não o usam."""


class Event(BaseModel):
    """Uma sessão concreta de um ``Course`` a ser agendada."""

    model_config = ConfigDict(frozen=True)

    id: str
    course_id: str
    block_index: int | None = None
    """Índice do bloco (tipologia) na disciplina; ``None`` = disciplina homogénea (legado)."""
    session_index: int = 0
    """Índice da sessão dentro do bloco (indexa ``block.session_minutes`` para a duração)."""
