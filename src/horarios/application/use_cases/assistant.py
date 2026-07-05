"""Assistente conversacional (use case) — Iteração 4.

Orquestra a terceira camada da framework: interpreta uma pergunta em linguagem natural,
invoca a camada de explicabilidade adequada e devolve a resposta verbalizada. A interpretação
é, nesta fase, **determinística** (deteção de intenção por palavras-chave + correspondência com
os nomes reais das disciplinas). Um futuro adapter de LLM poderá substituir o parser e/ou o
verbalizador, sem alterar esta lógica.

Consistente com o paper: o assistente **não gera nem altera** horários — apenas consulta as
camadas de otimização/explicabilidade e medeia a linguagem.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from horarios.application.ports.outbound.verbalizer import Verbalizer
from horarios.domain.model import Course, Problem, Timetable
from horarios.domain.services.explanation import (
    diagnose,
    explain_assignment,
    explain_unplaced,
)

AJUDA = (
    "Posso responder a perguntas como:\n"
    "  - 'Como está o horário?' (diagnóstico geral)\n"
    "  - 'Porque é que a aula de <disciplina> não foi colocada?'\n"
    "  - 'Justifica a aula de <disciplina>.'\n"
    "  - 'Ajuda' para veres esta lista."
)


def _norm(text: str) -> str:
    """Minúsculas sem acentos, para deteção robusta de palavras-chave e nomes."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return ascii_text.lower()


def parse_intent(question: str) -> str:
    """Deteta a intenção da pergunta: ajuda | diagnostico | porque_falta | justificar | desconhecido."""
    q = _norm(question)
    if any(k in q for k in ("ajuda", "o que podes", "o que sabes")):
        return "ajuda"
    if any(k in q for k in ("resumo", "diagnostic", "como esta", "estado", "qualidade", "geral")):
        return "diagnostico"
    if "justific" in q or (
        "porque" in q and any(k in q for k in ("ficou", "esta em", "aqui", "neste", "nesta"))
    ):
        return "justificar"
    if any(
        k in q
        for k in ("nao foi colocad", "nao colocad", "por colocar", "fora", "falta", "sem sala")
    ) or ("porque" in q and "nao" in q):
        return "porque_falta"
    return "desconhecido"


@dataclass
class Assistant:
    """Ponto único de diálogo sobre um horário concreto."""

    problem: Problem
    timetable: Timetable
    verbalizer: Verbalizer

    def ask(self, question: str) -> str:
        intent = parse_intent(question)
        if intent == "ajuda":
            return AJUDA
        if intent == "diagnostico":
            return self.verbalizer.diagnosis(diagnose(self.problem, self.timetable))
        if intent == "porque_falta":
            return self._answer_unplaced(question)
        if intent == "justificar":
            return self._answer_assignment(question)
        return "Não percebi a pergunta. Escreve 'ajuda' para veres o que posso responder."

    def _answer_unplaced(self, question: str) -> str:
        event_id = self._event_for(question, placed=False)
        if event_id is None:
            return (
                "Não encontrei nenhuma aula por colocar com esse nome. "
                "Tenta o nome exato da disciplina."
            )
        return self.verbalizer.unplaced(explain_unplaced(self.problem, self.timetable, event_id))

    def _answer_assignment(self, question: str) -> str:
        event_id = self._event_for(question, placed=True)
        if event_id is None:
            return "Não encontrei nenhuma aula colocada com esse nome."
        return self.verbalizer.assignment(
            explain_assignment(self.problem, self.timetable, event_id)
        )

    def _referenced_course(self, question: str) -> Course | None:
        """A disciplina cujo nome aparece na pergunta (a correspondência mais longa)."""
        q = _norm(question)
        best: Course | None = None
        for course in self.problem.courses:
            if _norm(course.name) in q and (best is None or len(course.name) > len(best.name)):
                best = course
        return best

    def _event_for(self, question: str, *, placed: bool) -> str | None:
        course = self._referenced_course(question)
        if course is None:
            return None
        placed_ids = {a.event_id for a in self.timetable.assignments}
        for event in self.problem.events:
            if event.course_id != course.id:
                continue
            if (event.id in placed_ids) == placed:
                return event.id
        return None
