"""Testes do assistente conversacional e do verbalizador determinístico."""

from __future__ import annotations

from datetime import time

from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.application.use_cases.assistant import Assistant, parse_intent
from horarios.domain.model import (
    Assignment,
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TimeSlot,
    Timetable,
)


def test_parse_intent() -> None:
    assert parse_intent("Ajuda") == "ajuda"
    assert parse_intent("Como está o horário?") == "diagnostico"
    assert parse_intent("Porque é que a aula de Redes não foi colocada?") == "porque_falta"
    assert parse_intent("Justifica a aula de Redes.") == "justificar"
    assert parse_intent("Bom dia") == "desconhecido"


def _problem() -> Problem:
    return Problem(
        rooms=(Room(id="r1", name="A", capacity=40), Room(id="small", name="P", capacity=10)),
        instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
        groups=(
            StudentGroup(id="g1", name="T1", size=30),
            StudentGroup(id="g2", name="T2", size=50),
        ),
        courses=(
            Course(
                id="c1",
                name="Redes de Computadores",
                programme="INF",
                instructor_id="i1",
                group_ids=("g1",),
            ),
            Course(
                id="c2",
                name="Base de Dados",
                programme="INF",
                instructor_id="i2",
                group_ids=("g2",),
            ),
        ),
        events=(Event(id="c1#1", course_id="c1"), Event(id="c2#1", course_id="c2")),
    )


def _assistant(timetable: Timetable) -> Assistant:
    return Assistant(_problem(), timetable, TemplateVerbalizer())


def test_assistant_diagnostico() -> None:
    tt = Timetable(
        assignments=(
            Assignment(
                event_id="c1#1",
                slot=TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0)),
                room_id="r1",
            ),
        )
    )
    answer = _assistant(tt).ask("Como está o horário?")
    assert "viável" in answer
    assert "1 de 2" in answer


def test_assistant_explains_unplaced_by_course_name() -> None:
    # c2 (Base de Dados) não colocado; a única sala com capacidade seria r1, mas está livre...
    # forçamos: só existe 'small' (cap 10) disponível para 50 alunos -> sem_sala.
    problem = Problem(
        rooms=(Room(id="small", name="P", capacity=10),),
        instructors=(Instructor(id="i2", name="Rui"),),
        groups=(StudentGroup(id="g2", name="T2", size=50),),
        courses=(
            Course(
                id="c2",
                name="Base de Dados",
                programme="INF",
                instructor_id="i2",
                group_ids=("g2",),
            ),
        ),
        events=(Event(id="c2#1", course_id="c2"),),
    )
    assistant = Assistant(problem, Timetable(), TemplateVerbalizer())
    answer = assistant.ask("Porque é que a aula de Base de Dados não foi colocada?")
    assert "Base de Dados" in answer
    assert "sala" in answer.lower()


def test_assistant_justifies_placed_course() -> None:
    tt = Timetable(
        assignments=(
            Assignment(
                event_id="c1#1",
                slot=TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0)),
                room_id="r1",
            ),
        )
    )
    answer = _assistant(tt).ask("Justifica a aula de Redes de Computadores")
    assert "Redes de Computadores" in answer
    assert "regras rígidas" in answer


def test_assistant_help_and_unknown() -> None:
    assistant = _assistant(Timetable())
    assert "Posso responder" in assistant.ask("ajuda")
    assert "Não percebi" in assistant.ask("qualquer coisa aleatória")
