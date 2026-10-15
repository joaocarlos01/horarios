"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  type Diagnosis,
  type InstanceSummary,
  type Instructor,
  type Problem,
  type Room,
  type RunResult,
  type TimetableEntry,
} from "@/lib/api";
import { DiagnosisPanel } from "@/components/diagnosis-panel";
import { MoveDialog } from "@/components/move-dialog";
import { TimetableGrid } from "@/components/timetable-grid";
import { VersionsPanel } from "@/components/versions-panel";
import { Badge, Button, Card } from "@/components/ui";
import { useIterations } from "@/lib/settings";

export default function HorariosPage() {
  const [problems, setProblems] = useState<Problem[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [summary, setSummary] = useState<InstanceSummary | null>(null);
  const iterations = useIterations();
  const [running, setRunning] = useState<null | "gerar" | "otimizar">(null);
  const [result, setResult] = useState<RunResult | null>(null);
  const [timetable, setTimetable] = useState<TimetableEntry[] | null>(null);
  const [diagnosis, setDiagnosis] = useState<Diagnosis | null>(null);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [instructors, setInstructors] = useState<Instructor[]>([]);
  const [editing, setEditing] = useState<TimetableEntry | null>(null);
  const [tab, setTab] = useState<"grelha" | "diagnostico">("grelha");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refreshProblems = useCallback(async () => {
    setProblems(await api.listProblems());
  }, []);

  useEffect(() => {
    refreshProblems().catch(() => setError("Não foi possível ligar ao servidor."));
  }, [refreshProblems]);

  function resetResults() {
    setResult(null);
    setTimetable(null);
    setDiagnosis(null);
  }

  async function selectProblem(id: number) {
    setBusy(true);
    setError(null);
    try {
      const s = await api.selectProblem(id);
      setActiveId(id);
      setSummary(s);
      const [r, ins] = await Promise.all([api.rooms(id), api.instructors(id)]);
      setRooms(r);
      setInstructors(ins);
      resetResults();
    } catch {
      setError("Não foi possível carregar a instância.");
    } finally {
      setBusy(false);
    }
  }

  async function importExample() {
    setBusy(true);
    setError(null);
    try {
      const created = await api.importToDb(`ESGTS ${new Date().toISOString().slice(0, 10)}`);
      await refreshProblems();
      await selectProblem(created.id);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível importar o ficheiro de exemplo.",
      );
    } finally {
      setBusy(false);
    }
  }

  const refreshActive = useCallback(async () => {
    try {
      const [tt, diag] = await Promise.all([api.timetable(), api.diagnosis()]);
      setTimetable(tt);
      setDiagnosis(diag);
      setResult({
        placed: diag.placed,
        total: diag.total,
        unplaced: diag.total - diag.placed,
        hard_violations: diag.hard_violations,
        soft_penalty: diag.soft_total,
      });
      setTab("grelha");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao atualizar o horário.");
    }
  }, []);

  async function run(kind: "gerar" | "otimizar") {
    setRunning(kind);
    setError(null);
    try {
      const r = kind === "gerar" ? await api.generate() : await api.optimize(iterations);
      setResult(r);
      const [tt, diag] = await Promise.all([api.timetable(), api.diagnosis()]);
      setTimetable(tt);
      setDiagnosis(diag);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao gerar o horário.");
    } finally {
      setRunning(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-gray-900">Horários</h1>
        <p className="mt-1 text-sm text-gray-500">
          Escolhe uma instância, gera e otimiza o horário, e visualiza o resultado.
        </p>
      </div>

      <Card>
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label htmlFor="problema" className="block text-sm font-medium text-gray-700">
              Instância
            </label>
            <select
              id="problema"
              value={activeId ?? ""}
              onChange={(e) => e.target.value && selectProblem(Number(e.target.value))}
              disabled={busy}
              className="mt-1 min-w-56 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
            >
              <option value="" disabled>
                {problems.length ? "Selecionar…" : "Sem instâncias"}
              </option>
              {problems.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <Button variant="secondary" onClick={importExample} disabled={busy}>
            Importar exemplo (ESGTS)
          </Button>
        </div>

        {summary && (
          <div className="mt-4 flex flex-wrap gap-2">
            <Badge>{summary.rooms} salas</Badge>
            <Badge>{summary.instructors} docentes</Badge>
            <Badge>{summary.groups} turmas</Badge>
            <Badge>{summary.courses} disciplinas</Badge>
            <Badge>{summary.events} aulas a agendar</Badge>
          </div>
        )}
      </Card>

      {summary && (
        <Card>
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="secondary" onClick={() => run("gerar")} disabled={running !== null}>
              {running === "gerar" ? "A gerar…" : "Gerar (rápido)"}
            </Button>
            <Button onClick={() => run("otimizar")} disabled={running !== null}>
              {running === "otimizar" ? "A otimizar…" : "Otimizar"}
            </Button>
            <span className="text-xs text-gray-500">
              Otimização: {iterations.toLocaleString("pt-PT")} iterações ·{" "}
              <Link href="/definicoes" className="underline hover:text-gray-700">
                ajustar
              </Link>
            </span>
          </div>

          {result && (
            <div className="mt-4 flex flex-wrap gap-2">
              <Badge tone={result.hard_violations === 0 ? "green" : "red"}>
                {result.hard_violations} violações rígidas
              </Badge>
              <Badge>
                {result.placed}/{result.total} colocadas
              </Badge>
              <Badge>penalização soft {result.soft_penalty.toFixed(0)}</Badge>
            </div>
          )}
        </Card>
      )}

      {error && <p className="text-sm text-red-600">{error}</p>}

      {(timetable || diagnosis) && (
        <div>
          <div className="mb-4 flex gap-1">
            <button
              onClick={() => setTab("grelha")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                tab === "grelha" ? "bg-gray-900 text-white" : "text-gray-600 hover:bg-gray-100"
              }`}
            >
              Grelha
            </button>
            <button
              onClick={() => setTab("diagnostico")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                tab === "diagnostico" ? "bg-gray-900 text-white" : "text-gray-600 hover:bg-gray-100"
              }`}
            >
              Diagnóstico
            </button>
          </div>

          {tab === "grelha" && timetable && (
            <TimetableGrid entries={timetable} onEdit={setEditing} />
          )}
          {tab === "diagnostico" && diagnosis && <DiagnosisPanel diagnosis={diagnosis} />}
        </div>
      )}

      {editing && (
        <MoveDialog
          entry={editing}
          rooms={rooms}
          onMoved={refreshActive}
          onClose={() => setEditing(null)}
        />
      )}

      {summary && (
        <Card>
          <h2 className="text-base font-semibold text-gray-900">Versões</h2>
          <p className="mt-1 mb-4 text-sm text-gray-500">
            Grava o horário atual, ramifica cenários e compara versões lado-a-lado.
          </p>
          <VersionsPanel
            problemId={activeId}
            canSave={timetable !== null}
            rooms={rooms}
            instructors={instructors}
            iterations={iterations}
            onActiveChanged={refreshActive}
          />
        </Card>
      )}
    </div>
  );
}
