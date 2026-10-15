"""Testes do importador do template normalizado → Problem."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter


def _build_template(path: Path, *, broken_ref: bool = False) -> None:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    salas = wb.create_sheet("Salas")
    salas.append(["Código", "Nome", "Capacidade", "Features", "Virtual"])
    salas.append(["SI2", "Sala SI2", 30, "computadores", "Não"])
    salas.append(["Teams", "Online", 999, "", "Sim"])

    docentes = wb.create_sheet("Docentes")
    docentes.append(["Código", "Nome"])
    docentes.append(["D001", "Ana Cruz"])

    indisp = wb.create_sheet("Indisponibilidades")
    indisp.append(["Docente", "Dia", "Início", "Fim"])
    indisp.append(["D001", "Sex", "14:00", "18:00"])

    turmas = wb.create_sheet("Turmas")
    turmas.append(["Código", "Curso", "Ano", "Turno", "Dimensão", "Nome"])
    turmas.append(["INF1", "INF", 1, "", 25, "LEI 1º"])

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
            "Tipo",
            "FeaturesRequeridas",
        ]
    )
    turma_ref = "INEXISTENTE" if broken_ref else "INF1"
    disc.append(
        ["INF-AED", "Algoritmos", "INF", 1, "D001", turma_ref, 2, 90, "TP", "computadores"]
    )

    wb.save(path)


def test_import_builds_problem(tmp_path: Path) -> None:
    template = tmp_path / "template.xlsx"
    _build_template(template)

    problem = ExcelTemplateImporter().import_problem(template)

    assert len(problem.rooms) == 2
    assert len(problem.instructors) == 1
    assert len(problem.groups) == 1
    assert len(problem.courses) == 1
    # carga semanal 2×90=180 min -> 2 sessões (120 + 60).
    assert len(problem.events) == 2
    assert {e.id for e in problem.events} == {"INF-AED#1", "INF-AED#2"}


def test_import_reads_unavailability_and_features(tmp_path: Path) -> None:
    template = tmp_path / "template.xlsx"
    _build_template(template)

    problem = ExcelTemplateImporter().import_problem(template)

    instructor = problem.instructor("D001")
    assert len(instructor.unavailability) == 1
    course = problem.course("INF-AED")
    assert course.required_features == frozenset({"computadores"})
    assert course.weekly_minutes == 180
    assert problem.room("Teams").is_virtual


def test_import_raises_on_broken_reference(tmp_path: Path) -> None:
    template = tmp_path / "template.xlsx"
    _build_template(template, broken_ref=True)

    with pytest.raises(ValueError, match="inexistente"):
        ExcelTemplateImporter().import_problem(template)
