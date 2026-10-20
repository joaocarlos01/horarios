"""Testes das funções puras de extração do horário legado (parsing e heurísticas)."""

from __future__ import annotations

from datetime import datetime, time

from horarios.adapters.outbound.importers.legacy_timetable import (
    _CourseAgg,
    _derive_groups,
    as_int,
    clean_text,
    duration_minutes,
    group_code,
    is_virtual_room,
    normalize_room_key,
    parse_time,
    room_capacity,
    room_features,
    slugify,
)


class TestParseTime:
    def test_accepts_time(self) -> None:
        assert parse_time(time(9, 30)) == time(9, 30)

    def test_accepts_datetime(self) -> None:
        assert parse_time(datetime(2026, 4, 14, 9, 0)) == time(9, 0)

    def test_parses_dirty_strings(self) -> None:
        assert parse_time("09:00") == time(9, 0)
        assert parse_time("08h30") == time(8, 30)
        assert parse_time("9h:00") == time(9, 0)

    def test_rejects_garbage(self) -> None:
        assert parse_time("abc") is None
        assert parse_time(None) is None


def test_duration_minutes() -> None:
    assert duration_minutes(time(9, 0), time(10, 30)) == 90
    # Fim à meia-noite (Excel guarda como 00:00): 22:00->00:00 = 120 min, não -1320.
    assert duration_minutes(time(22, 0), time(0, 0)) == 120
    assert duration_minutes(time(23, 0), time(0, 30)) == 90
    # Linha realmente invertida (não é meia-noite): fica grande e é filtrada por _MAX_DURATION.
    assert duration_minutes(time(14, 0), time(10, 0)) == 1200


def test_clean_text_collapses_whitespace() -> None:
    assert clean_text("  Joaquim   Reis ") == "Joaquim Reis"
    assert clean_text(None) is None
    assert clean_text("   ") is None


def test_as_int() -> None:
    assert as_int(2) == 2
    assert as_int(2.0) == 2
    assert as_int("3") == 3
    assert as_int(True) is None
    assert as_int("x") is None


class TestRoomHeuristics:
    def test_normalize_merges_case(self) -> None:
        assert normalize_room_key("SI2") == normalize_room_key("Si2") == "SI2"

    def test_virtual_detection(self) -> None:
        assert is_virtual_room("TEAMS")
        assert not is_virtual_room("SI2")

    def test_capacity_by_type(self) -> None:
        assert room_capacity("TEAMS", virtual=True) == 999
        assert room_capacity("LABR", virtual=False) == 24
        assert room_capacity("SI2", virtual=False) == 30
        assert room_capacity("M4", virtual=False) == 50
        assert room_capacity("1.1", virtual=False) == 40
        assert room_capacity("2.3", virtual=False) == 40

    def test_features(self) -> None:
        assert "computadores" in room_features("SI2")
        assert "rede" in room_features("LABR")
        assert room_features("1.1") == []


def test_group_code() -> None:
    assert group_code("INF", 1, None) == "INF1"
    assert group_code("GE", 1, "TA") == "GE1-TA"
    assert group_code("Mgest", None, None) == "Mgest"


def test_slugify() -> None:
    assert slugify("Algoritmos e Estrutura de Dados") == "AEED"
    assert slugify("Matemática Aplicada à Gestão") == "MAAG"


def test_derive_groups_masters_get_own_cohort() -> None:
    # Licenciatura: duas disciplinas do mesmo curso/ano partilham a turma.
    k1 = ("D1", "INF", 1, "Prof A", None)
    k2 = ("D2", "INF", 1, "Prof B", None)
    # Mestrado (ano None): cada disciplina tem a sua coorte.
    k3 = ("M1", "Mgest", None, "Prof C", None)
    k4 = ("M2", "Mgest", None, "Prof D", None)
    courses = {
        k1: _CourseAgg("D1", "INF", 1, "Prof A", None),
        k2: _CourseAgg("D2", "INF", 1, "Prof B", None),
        k3: _CourseAgg("M1", "Mgest", None, "Prof C", None),
        k4: _CourseAgg("M2", "Mgest", None, "Prof D", None),
    }
    codes = {k1: "INF-D1", k2: "INF-D2", k3: "Mgest-M1", k4: "Mgest-M2"}

    group_rows, course_group = _derive_groups(courses, codes)

    assert course_group[k1] == course_group[k2] == "INF1"  # licenciaturas partilham
    assert course_group[k3] != course_group[k4]  # mestrados distintos
    assert course_group[k3] == "T-Mgest-M1"
    assert len(group_rows) == 3


def test_derive_groups_theoretical_spans_all_turnos() -> None:
    # Teórica (turno None) + duas práticas (TA, TB) do mesmo curso/ano.
    kt = ("Teo", "INF", 1, "Prof A", None)
    ka = ("Pra", "INF", 1, "Prof A", "TA")
    kb = ("Pra", "INF", 1, "Prof A", "TB")
    courses = {
        kt: _CourseAgg("Teo", "INF", 1, "Prof A", None),
        ka: _CourseAgg("Pra", "INF", 1, "Prof A", "TA"),
        kb: _CourseAgg("Pra", "INF", 1, "Prof A", "TB"),
    }
    codes = {kt: "INF-Teo", ka: "INF-Pra", kb: "INF-Pra2"}

    _, course_group = _derive_groups(courses, codes)

    # a teórica pertence a TODOS os turnos; cada prática ao seu turno.
    assert course_group[kt] == "INF1-TA;INF1-TB"
    assert course_group[ka] == "INF1-TA"
    assert course_group[kb] == "INF1-TB"
