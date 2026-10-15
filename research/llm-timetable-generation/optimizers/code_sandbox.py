"""Execução isolada de código gerado por LLM (Engine B).

O Engine B pede ao LLM que **escreva** um script OR-Tools; esse código não é de confiança e
tem de correr isolado. O ``DockerRunner`` executa-o dentro de um contentor efémero:

- **sem rede** (``--network none``);
- **sem acesso ao disco do host** — os ficheiros entram/saem por ``docker cp`` (não há
  bind-mount), evitando também problemas de caminhos/permissões no Windows;
- **capabilities removidas** e limites de memória/CPU/PIDs;
- destruído no fim (``docker rm -f``).

Contrato: o script recebe ``/work/problem.json`` e deve escrever ``/work/solution.json``.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class RunOutcome:
    """Resultado de uma execução no sandbox."""

    solution_json: str | None
    error: str | None


class CodeRunner(Protocol):
    """Executa código Python, fornecendo ``problem.json`` e recolhendo ``solution.json``."""

    def run(self, code: str, problem_json: str) -> RunOutcome: ...


class DockerRunner:
    """Executa o script gerado dentro de um contentor Docker isolado e descartável."""

    def __init__(
        self,
        *,
        image: str = "horarios-solver:latest",
        timeout: float = 60.0,
        memory: str = "512m",
        cpus: str = "2",
    ) -> None:
        self._image = image
        self._timeout = timeout
        self._memory = memory
        self._cpus = cpus

    def _docker(self, *args: str, timeout: float | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["docker", *args], capture_output=True, text=True, timeout=timeout
        )

    def run(self, code: str, problem_json: str) -> RunOutcome:
        workdir = Path(tempfile.mkdtemp(prefix="horarios_sandbox_"))
        (workdir / "solver.py").write_text(code, encoding="utf-8")
        (workdir / "problem.json").write_text(problem_json, encoding="utf-8")
        try:
            created = self._docker(
                "create",
                "--network", "none",
                "--memory", self._memory,
                "--cpus", self._cpus,
                "--pids-limit", "128",
                "--cap-drop", "ALL",
                self._image,
                "python", "/work/solver.py",
            )
            if created.returncode != 0:
                return RunOutcome(None, f"docker create falhou: {created.stderr.strip()}")
            cid = created.stdout.strip()
            try:
                cp_in_ok = all(
                    self._docker("cp", str(workdir / name), f"{cid}:/work/{name}").returncode == 0
                    for name in ("solver.py", "problem.json")
                )
                if not cp_in_ok:
                    return RunOutcome(None, "docker cp (input) falhou")
                try:
                    ran = self._docker("start", "-a", cid, timeout=self._timeout)
                except subprocess.TimeoutExpired:
                    return RunOutcome(None, f"timeout após {self._timeout:.0f}s")
                copied = self._docker("cp", f"{cid}:/work/solution.json", str(workdir / "solution.json"))
                if copied.returncode != 0:
                    detail = ran.stderr.strip() or ran.stdout.strip() or "sem solution.json"
                    return RunOutcome(None, detail[-2000:])
                return RunOutcome((workdir / "solution.json").read_text(encoding="utf-8"), None)
            finally:
                self._docker("rm", "-f", cid)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
