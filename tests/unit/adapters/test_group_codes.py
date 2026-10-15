"""Derivação do turno a partir do código da turma (group_turno)."""

from __future__ import annotations

from horarios.adapters.outbound.persistence.sql.problem_repository import group_turno


def test_licenciatura_codes_yield_turno() -> None:
    assert group_turno("INF1-TA", "INF", 1) == "TA"
    assert group_turno("CF1-TB", "CF", 1) == "TB"
    assert group_turno("GE2-TC", "GE", 2) == "TC"


def test_year_group_without_suffix_has_no_turno() -> None:
    assert group_turno("INF1", "INF", 1) is None
    assert group_turno("AZB2", "AZB", 2) is None


def test_mestrado_codes_have_no_turno() -> None:
    # Mestrados usam <PROG>-<módulo> (sem ano) -> não há turno a extrair.
    assert group_turno("MCF-CDGE", "MCF", 1) is None
    assert group_turno("MIA-BD", "MIA", 1) is None


def test_missing_attrs_return_none() -> None:
    assert group_turno("INF1-TA", None, 1) is None
    assert group_turno("INF1-TA", "INF", None) is None
