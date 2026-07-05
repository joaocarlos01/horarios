"""Verbalizador determinístico (baseado em templates) — Iteração 4.

Implementa o port ``Verbalizer`` sem qualquer dependência externa: transforma as explicações
estruturadas em frases em português. É a "rede de segurança" da camada conversacional — o
sistema fala mesmo sem nenhum LLM instalado. Um adapter de LLM pode substituí-lo mais tarde
para respostas mais naturais, implementando o mesmo protocolo.
"""

from __future__ import annotations

from collections import Counter

from horarios.domain.services.explanation import (
    AssignmentExplanation,
    Diagnosis,
    FreeRequestExplanation,
    UnplacedReason,
)

_REASON_PHRASE: dict[str, str] = {
    "docente_indisponivel": "os docentes estão indisponíveis nesses horários",
    "docente_ocupado": "os docentes já estão ocupados nos horários livres das turmas",
    "turma_ocupada": "as turmas já têm a semana cheia",
    "sem_sala": "não há salas com capacidade suficiente livres",
    "colocavel": "faltou apenas tempo de otimização",
}


class TemplateVerbalizer:
    """Adapter determinístico que verbaliza explicações com templates."""

    def diagnosis(self, diagnosis: Diagnosis) -> str:
        estado = (
            "está viável (zero violações rígidas)"
            if diagnosis.hard_violations == 0
            else f"está inviável, com {diagnosis.hard_violations} violações rígidas"
        )
        partes = [
            f"O horário {estado}. Consegui colocar {diagnosis.placed} de "
            f"{diagnosis.total_events} aulas."
        ]
        maior = max(diagnosis.soft_breakdown, key=lambda b: b.penalty, default=None)
        if maior is not None and maior.penalty > 0:
            partes.append(
                f"A penalização de qualidade é {diagnosis.soft_total:.0f}, sobretudo por "
                f"causa de {maior.description.lower()}."
            )
        if diagnosis.unplaced_reasons:
            dominante = Counter(r.reason for r in diagnosis.unplaced_reasons).most_common(1)[0][0]
            partes.append(
                f"Ficaram {len(diagnosis.unplaced_reasons)} aulas por colocar, principalmente "
                f"porque {_REASON_PHRASE.get(dominante, dominante)}."
            )
        return " ".join(partes)

    def assignment(self, explanation: AssignmentExplanation) -> str:
        if not explanation.placed:
            return (
                f"A aula de {explanation.course_name} não ficou colocada. "
                f"{explanation.trade_offs[0] if explanation.trade_offs else ''}".strip()
            )
        frase = f"{explanation.detail} Respeita todas as regras rígidas do horário."
        diretos = [t for t in explanation.trade_offs if not t.startswith("Sem penalizações")]
        if diretos:
            frase += " Em contrapartida: " + "; ".join(diretos) + "."
        else:
            frase += " Não implica quaisquer compromissos de qualidade."
        return frase

    def unplaced(self, reason: UnplacedReason) -> str:
        return (
            f"A aula de {reason.course_name} não foi colocada porque "
            f"{_REASON_PHRASE.get(reason.reason, reason.reason)}. {reason.suggestion}"
        )

    def free_request(self, explanation: FreeRequestExplanation) -> str:
        linhas = [explanation.summary]
        for blocker in explanation.blockers:
            linhas.append(f"  - {blocker.course_name}: {blocker.note}.")
        return "\n".join(linhas)
