"""Testes do empacotamento de sessões (regra de desdobramento por omissão)."""

from __future__ import annotations

import math

from horarios.domain.services.session_packing import is_valid_session, pack_sessions


def test_pack_sessions_examples() -> None:
    assert pack_sessions(60) == (60,)  # 1h
    assert pack_sessions(120) == (120,)  # 2h
    assert pack_sessions(150) == (150,)  # 2h30
    assert pack_sessions(180) == (120, 60)  # 3h -> 2h + 1h
    assert pack_sessions(240) == (150, 90)  # 4h -> 2h30 + 1h30
    assert pack_sessions(210) == (150, 60)  # 3h30 -> 2h30 + 1h
    assert pack_sessions(300) == (150, 150)  # 5h
    assert pack_sessions(360) == (150, 150, 60)  # 6h -> 2h30 + 2h30 + 1h
    assert pack_sessions(420) == (150, 150, 120)  # 7h


def test_pack_sessions_is_minimal_valid_and_sums() -> None:
    for total in range(60, 601, 30):
        sessions = pack_sessions(total)
        assert sum(sessions) == total
        assert all(is_valid_session(s) for s in sessions)
        assert len(sessions) == math.ceil(total / 150)  # menor nº de sessões


def test_pack_sessions_edge_cases() -> None:
    assert pack_sessions(0) == ()
    assert pack_sessions(30) == (30,)  # abaixo de 1h -> devolvido como está (validação trata)


def test_is_valid_session() -> None:
    assert is_valid_session(60) and is_valid_session(150)
    assert not is_valid_session(30)  # < 1h
    assert not is_valid_session(180)  # > 2h30
    assert not is_valid_session(75)  # não é múltiplo de 30
