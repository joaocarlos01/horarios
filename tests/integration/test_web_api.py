"""Testes de integração da API HTTP (FastAPI TestClient), com autenticação."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from horarios.adapters.inbound.web.app import create_app
from horarios.adapters.inbound.web.security import hash_password
from horarios.adapters.outbound.persistence.sql.models import Base
from horarios.adapters.outbound.persistence.sql.user_repository import SqlUserRepository


def _factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)


def _seeded_factory() -> sessionmaker[Session]:
    factory = _factory()
    SqlUserRepository(factory).create("admin", hash_password("secret"), "admin")
    return factory


@pytest.fixture
def anon_client() -> TestClient:
    return TestClient(create_app(_seeded_factory()))


@pytest.fixture
def client() -> TestClient:
    c = TestClient(create_app(_seeded_factory()))
    token = c.post("/api/auth/login", json={"username": "admin", "password": "secret"}).json()[
        "access_token"
    ]
    c.headers.update({"Authorization": f"Bearer {token}"})
    return c


def _build_template(path: Path) -> None:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    salas = wb.create_sheet("Salas")
    salas.append(["Código", "Nome", "Capacidade", "Features", "Virtual"])
    salas.append(["SI2", "Sala SI2", 40, "computadores", "Não"])
    docentes = wb.create_sheet("Docentes")
    docentes.append(["Código", "Nome"])
    docentes.append(["D001", "Ana Cruz"])
    wb.create_sheet("Indisponibilidades").append(["Docente", "Dia", "Início", "Fim"])
    wb.create_sheet("Preferencias").append(["Docente", "Dia", "Início", "Fim"])
    turmas = wb.create_sheet("Turmas")
    turmas.append(["Código", "Curso", "Ano", "Turno", "Dimensão", "Nome"])
    turmas.append(["INF1", "INF", 1, "", 30, "LEI 1º"])
    disc = wb.create_sheet("Disciplinas")
    disc.append(
        [
            "Código",
            "Nome",
            "Curso",
            "Ano",
            "Docente",
            "Turmas",
            "SessõesSemana",
            "DuraçãoMin",
            "Online",
            "Tipo",
            "FeaturesRequeridas",
        ]
    )
    disc.append(["INF-AED", "Algoritmos", "INF", 1, "D001", "INF1", 2, 90, "Não", "TP", ""])
    wb.save(path)


def test_health_is_open(anon_client: TestClient) -> None:
    assert anon_client.get("/api/health").json() == {"status": "ok"}


def test_login_success_and_me(anon_client: TestClient) -> None:
    resp = anon_client.post("/api/auth/login", json={"username": "admin", "password": "secret"})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    me = anon_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json() == {"username": "admin", "role": "admin"}


def test_login_wrong_password(anon_client: TestClient) -> None:
    resp = anon_client.post("/api/auth/login", json={"username": "admin", "password": "errada"})
    assert resp.status_code == 401


def test_protected_endpoint_requires_token(anon_client: TestClient) -> None:
    assert anon_client.get("/api/timetable").status_code in (401, 403)


def test_full_flow_authenticated(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)

    summary = client.post("/api/import", json={"path": str(template)})
    assert summary.status_code == 200
    assert summary.json()["events"] == 2

    run = client.post("/api/optimize", json={"iterations": 500})
    assert run.status_code == 200
    assert run.json()["hard_violations"] == 0

    entries = client.get("/api/timetable").json()
    assert len(entries) == run.json()["placed"]

    diag = client.get("/api/diagnosis").json()
    assert diag["viable"] is True
    assert len(diag["soft_breakdown"]) == 5

    answer = client.post("/api/ask", json={"question": "Como está o horário?"})
    assert "horário" in answer.json()["answer"]


def test_import_missing_file_returns_404(client: TestClient) -> None:
    assert client.post("/api/import", json={"path": "nao/existe.xlsx"}).status_code == 404


def test_problem_persistence_and_crud(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)

    # Importar para BD cria um problema.
    imported = client.post("/api/problems/import", json={"name": "Teste", "path": str(template)})
    assert imported.status_code == 200
    pid = imported.json()["id"]
    assert client.get("/api/problems").json() == [{"id": pid, "name": "Teste"}]

    # As entidades foram persistidas.
    rooms = client.get(f"/api/problems/{pid}/rooms").json()
    assert {r["code"] for r in rooms} == {"SI2"}
    assert len(client.get(f"/api/problems/{pid}/courses").json()) == 1

    # CRUD: criar, editar e apagar uma sala.
    created = client.post(
        f"/api/problems/{pid}/rooms",
        json={"code": "M1", "name": "Anfiteatro", "capacity": 80, "features": ["projetor"]},
    ).json()
    assert created["capacity"] == 80
    updated = client.put(
        f"/api/rooms/{created['id']}",
        json={"code": "M1", "name": "Anfiteatro", "capacity": 100, "features": []},
    ).json()
    assert updated["capacity"] == 100
    assert client.delete(f"/api/rooms/{created['id']}").status_code == 200
    assert {r["code"] for r in client.get(f"/api/problems/{pid}/rooms").json()} == {"SI2"}

    # Selecionar o problema carrega-o e permite otimizar.
    summary = client.post(f"/api/problems/{pid}/select")
    assert summary.json()["events"] == 2
    assert client.post("/api/optimize", json={"iterations": 300}).json()["hard_violations"] == 0


def test_version_tree_flow(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/problems/import", json={"name": "V", "path": str(template)})
    client.post("/api/optimize", json={"iterations": 300})

    # Gravar versão (raiz).
    root = client.post("/api/versions", json={"name": "Base"}).json()
    assert root["kind"] == "optimized"
    assert root["parent_id"] is None
    assert len(client.get("/api/versions").json()) == 1

    # Ramificar num cenário (filho).
    child = client.post(f"/api/versions/{root['id']}/branch", json={"name": "Cenário"}).json()
    assert child["parent_id"] == root["id"]
    assert child["kind"] == "scenario"
    assert len(client.get("/api/versions").json()) == 2

    # Carregar uma versão como horário ativo.
    loaded = client.post(f"/api/versions/{root['id']}/load")
    assert loaded.status_code == 200
    assert loaded.json()["placed"] == root["placed"]

    # Comparar lado-a-lado.
    cmp = client.get(f"/api/versions/{root['id']}/compare/{child['id']}").json()
    assert cmp["left"]["version"]["id"] == root["id"]
    assert cmp["right"]["version"]["id"] == child["id"]
    assert len(cmp["left"]["entries"]) == root["placed"]

    # Apagar uma versão com filhos é bloqueado.
    assert client.delete(f"/api/versions/{root['id']}").status_code == 409

    # Apagar o filho e depois a raiz.
    assert client.delete(f"/api/versions/{child['id']}").status_code == 200
    assert client.delete(f"/api/versions/{root['id']}").status_code == 200
    assert client.get("/api/versions").json() == []


def test_save_version_requires_working_timetable(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/problems/import", json={"name": "X", "path": str(template)})
    # Sem gerar horário: não há o que gravar.
    assert client.post("/api/versions", json={"name": "x"}).status_code == 409


def test_save_version_requires_persisted_instance(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/import", json={"path": str(template)})  # em memória, não persistido
    client.post("/api/optimize", json={"iterations": 200})
    assert client.post("/api/versions", json={"name": "x"}).status_code == 409


def test_edit_move_reports_conflicts(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/problems/import", json={"name": "E", "path": str(template)})
    client.post("/api/optimize", json={"iterations": 300})

    entries = client.get("/api/timetable").json()
    assert len(entries) >= 2
    e0, e1 = entries[0]["event_id"], entries[1]["event_id"]

    # Mover é válido e devolve resultado + conflitos.
    moved = client.post(
        "/api/timetable/move",
        json={"event_id": e0, "day": 2, "start": "09:00", "room_id": "SI2"},
    )
    assert moved.status_code == 200
    assert "run_result" in moved.json()

    # Empilhar e1 no mesmo slot/sala gera conflitos, todos a envolver e1.
    stacked = client.post(
        "/api/timetable/move",
        json={"event_id": e1, "day": 2, "start": "09:00", "room_id": "SI2"},
    ).json()
    assert len(stacked["conflicts"]) > 0
    assert all(e1 in c["involved"] for c in stacked["conflicts"])

    # Entradas inválidas.
    assert (
        client.post(
            "/api/timetable/move",
            json={"event_id": e0, "day": 9, "start": "09:00", "room_id": "SI2"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/timetable/move",
            json={"event_id": "NOPE", "day": 2, "start": "09:00", "room_id": "SI2"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/timetable/move",
            json={"event_id": e0, "day": 2, "start": "09:00", "room_id": "ZZ"},
        ).status_code
        == 404
    )


def test_edit_swap_and_unassign(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/problems/import", json={"name": "S", "path": str(template)})
    client.post("/api/optimize", json={"iterations": 300})

    entries = client.get("/api/timetable").json()
    a, b = entries[0]["event_id"], entries[1]["event_id"]

    assert client.post("/api/timetable/swap", json={"event_a": a, "event_b": b}).status_code == 200

    before = len(client.get("/api/timetable").json())
    un = client.post("/api/timetable/unassign", json={"event_id": a}).json()
    assert un["run_result"]["placed"] == before - 1

    # Trocar com um evento não agendado é rejeitado.
    assert client.post("/api/timetable/swap", json={"event_a": a, "event_b": b}).status_code == 409


def test_scenario_flow(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/problems/import", json={"name": "C", "path": str(template)})
    client.post("/api/optimize", json={"iterations": 300})
    root = client.post("/api/versions", json={"name": "Base"}).json()
    scen = client.post(f"/api/versions/{root['id']}/branch", json={"name": "Cenário"}).json()

    # Adicionar alteração (SI2 indisponível 3ª feira) e listar.
    ch = client.post(
        f"/api/versions/{scen['id']}/changes",
        json={"kind": "room_unavailable", "target": "SI2", "day": 2, "start": "08:00", "end": "23:00"},
    )
    assert ch.status_code == 200
    assert len(client.get(f"/api/versions/{scen['id']}/changes").json()) == 1

    # Re-resolver o cenário: continua viável e evita a 3ª feira (única sala indisponível).
    r = client.post(f"/api/versions/{scen['id']}/resolve", json={"iterations": 300})
    assert r.status_code == 200
    assert r.json()["hard_violations"] == 0
    entries = client.get("/api/timetable").json()
    assert entries and all(e["day_index"] != 2 for e in entries)

    # Intervalo inválido → 400.
    assert (
        client.post(
            f"/api/versions/{scen['id']}/changes",
            json={"kind": "room_unavailable", "target": "SI2", "day": 2, "start": "10:00", "end": "09:00"},
        ).status_code
        == 400
    )

    # Remover a alteração.
    assert client.delete(f"/api/scenario-changes/{ch.json()['id']}").status_code == 200
    assert client.get(f"/api/versions/{scen['id']}/changes").json() == []

    # Alterações só se aplicam a cenários: no root (optimized) → 409.
    assert (
        client.post(
            f"/api/versions/{root['id']}/changes",
            json={"kind": "room_unavailable", "target": "SI2", "day": 2, "start": "08:00", "end": "23:00"},
        ).status_code
        == 409
    )


def test_agent_chat_falls_back_without_ollama(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/problems/import", json={"name": "A", "path": str(template)})
    client.post("/api/optimize", json={"iterations": 300})

    # Sem Ollama a correr nos testes, o agente recorre ao assistente determinístico.
    reply = client.post("/api/agent/chat", json={"question": "como está o horário?"})
    assert reply.status_code == 200
    body = reply.json()
    assert body["answer"]
    assert body["proposed_actions"] == []


def test_agent_act_executes_confirmed_move(client: TestClient, tmp_path: Path) -> None:
    template = tmp_path / "t.xlsx"
    _build_template(template)
    client.post("/api/problems/import", json={"name": "B", "path": str(template)})
    client.post("/api/optimize", json={"iterations": 300})

    event_id = client.get("/api/timetable").json()[0]["event_id"]
    acted = client.post(
        "/api/agent/act",
        json={
            "tool": "move_event",
            "args": {"event_id": event_id, "day": 2, "start": "09:00", "room_id": "SI2"},
        },
    )
    assert acted.status_code == 200
    assert "run_result" in acted.json()

    # Ferramenta desconhecida → 400.
    assert client.post("/api/agent/act", json={"tool": "nope", "args": {}}).status_code == 400
