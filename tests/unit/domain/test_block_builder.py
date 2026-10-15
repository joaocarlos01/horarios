"""Testes das regras de construção de blocos (audiência por tipo, PL→lab, desdobramento)."""

from __future__ import annotations

from horarios.domain.services.block_builder import block_audience, build_block


def test_theoretical_spans_all_turnos_of_the_year() -> None:
    block = build_block("T", "profA", 240, year_group_ids=("EI1-TA", "EI1-TB"))

    assert block.kind == "T"
    assert block.instructor_id == "profA"
    assert block.group_ids == ("EI1-TA", "EI1-TB")  # T → todos os turnos
    assert block.session_minutes == (150, 90)  # 4h empacotado (packing por omissão)


def test_practical_is_per_turno_and_uses_packing() -> None:
    block = build_block(
        "P", "profB", 120, year_group_ids=("EI1-TA", "EI1-TB"), turno_group_id="EI1-TA"
    )

    assert block.group_ids == ("EI1-TA",)  # P → só o turno
    assert block.session_minutes == (120,)


def test_pl_requires_laboratory() -> None:
    block = build_block("PL", "profB", 60, year_group_ids=("EI1-TA",), turno_group_id="EI1-TA")

    assert "laboratorio" in block.required_features


def test_explicit_sessions_override_packing() -> None:
    block = build_block(
        "P", "profB", 120, year_group_ids=(), turno_group_id="EI1-TA", session_minutes=(60, 60)
    )

    assert block.session_minutes == (60, 60)  # desdobramento explícito nos dados


def test_online_flag_is_carried() -> None:
    block = build_block("TP", "profA", 90, year_group_ids=("EI1-TA", "EI1-TB"), online=True)

    assert block.online is True
    assert block.group_ids == ("EI1-TA", "EI1-TB")  # TP também é de ano


def test_block_audience_rule() -> None:
    year = ("EI1-TA", "EI1-TB")
    assert block_audience("T", year, None) == year
    assert block_audience("TP", year, "EI1-TA") == year
    assert block_audience("P", year, "EI1-TA") == ("EI1-TA",)
    assert block_audience("PL", year, None) == year  # P/PL sem turno → recai no ano
