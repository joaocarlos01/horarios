"""Teste de integração do Engine B: execução real no sandbox Docker.

Isola "o sandbox funciona" de "o gemma escreve bom código": injeta um script OR-Tools
**conhecido** (importa cp_model, prova que a imagem tem OR-Tools) e verifica que o pipeline
docker create -> cp -> start -> cp -> parse produz um horário viável. Só corre se o Docker e a
imagem ``horarios-solver`` estiverem disponíveis; caso contrário, é ignorado.
"""

from __future__ import annotations

import shutil
import subprocess

import pytest

from horarios.adapters.outbound.optimizers.llm_codegen_generator import LLMCodegenGenerator
from horarios.domain.model import Course, Event, Instructor, Problem, Room, StudentGroup
from horarios.domain.services.evaluation import hard_violations


def _docker_ready() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        ps = subprocess.run(["docker", "ps"], capture_output=True, timeout=15)
        img = subprocess.run(
            ["docker", "image", "inspect", "horarios-solver:latest"],
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return ps.returncode == 0 and img.returncode == 0


pytestmark = [
    pytest.mark.integration,
    pytest.mark.slow,
    pytest.mark.skipif(not _docker_ready(), reason="Docker/imagem horarios-solver indisponível"),
]

_PROBLEM = Problem(
    rooms=(Room(id="r1", name="A", capacity=40), Room(id="r2", name="B", capacity=40)),
    instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
    groups=(StudentGroup(id="g1", name="T1", size=30), StudentGroup(id="g2", name="T2", size=30)),
    courses=(
        Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
        Course(id="c2", name="C2", programme="P", instructor_id="i2", group_ids=("g2",)),
    ),
    events=(Event(id="c1#1", course_id="c1"), Event(id="c2#1", course_id="c2")),
)

# Script "conhecido": importa OR-Tools (prova a imagem) e coloca os eventos em horas distintas.
_SOLVER = """
import json
from ortools.sat.python import cp_model

_ = cp_model.CpModel()  # prova que a imagem tem OR-Tools


def to_min(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def hhmm(x):
    return f"{x // 60:02d}:{x % 60:02d}"


P = json.load(open("problem.json"))
grid = P["grid"]
cur = to_min(grid["first_start"])
phys = [r for r in P["rooms"] if not r["is_virtual"]]
virtual = P.get("virtual_room_id")
assigns = []
for e in P["events"]:
    if e["online"] and virtual:
        room = virtual
    else:
        room = next(
            (r["id"] for r in phys
             if r["capacity"] >= e["size"]
             and set(e["required_features"]).issubset(set(r["features"]))),
            phys[0]["id"],
        )
    assigns.append({"event_id": e["event_id"], "day": grid["days"][0],
                    "start": hhmm(cur), "room_id": room})
    cur += e["session_minutes"]
json.dump({"assignments": assigns}, open("solution.json", "w"))
"""


def test_engine_b_runs_generated_code_in_docker() -> None:
    generator = LLMCodegenGenerator(
        generate=lambda _prompt: f"```python\n{_SOLVER}\n```", max_repair=0
    )

    result = generator.generate(_PROBLEM)

    assert result.placed == len(_PROBLEM.events)
    assert hard_violations(result.timetable, _PROBLEM) == []
