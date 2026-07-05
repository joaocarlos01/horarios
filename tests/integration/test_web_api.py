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
    assert len(diag["soft_breakdown"]) == 4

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
