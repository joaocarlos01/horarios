"use client";

// Painel de versões do horário: árvore de versões/cenários com gravar, carregar,
// ramificar (cenário), comparar lado-a-lado e apagar. Vive na página de Horários,
// onde o horário de trabalho está à frente do utilizador.

import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  type Compare,
  type Instructor,
  type Room,
  type Version,
} from "@/lib/api";
import { ScenarioDialog } from "./scenario-dialog";
import { TimetableGrid } from "./timetable-grid";
import { Badge, Button } from "./ui";

const KIND_LABEL: Record<string, string> = {
  generated: "Gerado",
  optimized: "Otimizado",
  scenario: "Cenário",
  edit: "Edição",
};

function fmtDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString("pt-PT", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

// Ordena as versões em árvore (raízes primeiro, filhos indentados), preservando a
// ordem da API (mais recentes primeiro) entre irmãos.
function treeOrder(versions: Version[]): { v: Version; depth: number }[] {
  const ids = new Set(versions.map((v) => v.id));
  const byParent = new Map<number | null, Version[]>();
  for (const v of versions) {
    const key = v.parent_id !== null && ids.has(v.parent_id) ? v.parent_id : null;
    (byParent.get(key) ?? byParent.set(key, []).get(key)!).push(v);
  }
  const out: { v: Version; depth: number }[] = [];
  const visit = (parent: number | null, depth: number) => {
    for (const v of byParent.get(parent) ?? []) {
      out.push({ v, depth });
      visit(v.id, depth + 1);
    }
  };
  visit(null, 0);
  return out;
}

function Metrics({ v }: { v: Version }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      <Badge tone={v.hard_violations === 0 ? "green" : "red"}>{v.hard_violations ?? "—"} rígidas</Badge>
      <Badge>
        {v.placed ?? "—"}/{v.total_events ?? "—"}
      </Badge>
      <Badge>soft {v.soft_penalty ?? "—"}</Badge>
    </span>
  );
}

export function VersionsPanel({
  problemId,
  canSave,
  rooms,
  instructors,
  iterations,
  onActiveChanged,
}: {
  problemId: number | null;
  canSave: boolean;
  rooms: Room[];
  instructors: Instructor[];
  iterations: number;
  onActiveChanged: () => void;
}) {
  const [versions, setVersions] = useState<Version[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [comparison, setComparison] = useState<Compare | null>(null);
  const [scenarioVersion, setScenarioVersion] = useState<Version | null>(null);

  const reload = useCallback(() => {
    if (problemId === null) {
      setVersions([]);
      return;
    }
    api
      .versions()
      .then(setVersions)
      .catch(() => setError("Falha ao carregar as versões."));
  }, [problemId]);

  useEffect(() => {
    setCompareIds([]);
    setComparison(null);
    reload();
  }, [reload]);

  const fail = (err: unknown, fallback: string) =>
    setError(err instanceof ApiError ? err.message : fallback);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.saveVersion(name.trim() || null);
      setName("");
      reload();
    } catch (err) {
      fail(err, "Falha ao gravar a versão.");
    } finally {
      setBusy(false);
    }
  }

  async function load(v: Version) {
    setBusy(true);
    setError(null);
    try {
      await api.loadVersion(v.id);
      onActiveChanged();
    } catch (err) {
      fail(err, "Falha ao carregar a versão.");
    } finally {
      setBusy(false);
    }
  }

  async function branch(v: Version) {
    const label = window.prompt("Nome do cenário:", `Cenário de ${v.name ?? `#${v.id}`}`);
    if (label === null) return;
    setBusy(true);
    setError(null);
    try {
      await api.branchVersion(v.id, label.trim() || null);
      reload();
      onActiveChanged();
    } catch (err) {
      fail(err, "Falha ao ramificar.");
    } finally {
      setBusy(false);
    }
  }

  async function editObs(v: Version) {
    const text = window.prompt("Observações da versão:", v.observacoes ?? "");
    if (text === null) return;
    setBusy(true);
    setError(null);
    try {
      await api.setObservacoes(v.id, text.trim() || null);
      reload();
    } catch (err) {
      fail(err, "Falha ao guardar observações.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(v: Version) {
    if (!window.confirm(`Apagar a versão "${v.name ?? `#${v.id}`}"?`)) return;
    setBusy(true);
    setError(null);
    try {
      await api.deleteVersion(v.id);
      setCompareIds((prev) => prev.filter((x) => x !== v.id));
      reload();
    } catch (err) {
      fail(err, "Falha ao apagar.");
    } finally {
      setBusy(false);
    }
  }

  const toggleCompare = (id: number) =>
    setCompareIds((prev) =>
      prev.includes(id)
        ? prev.filter((x) => x !== id)
        : prev.length < 2
          ? [...prev, id]
          : prev,
    );

  async function runCompare() {
    if (compareIds.length !== 2) return;
    setBusy(true);
    setError(null);
    try {
      setComparison(await api.compareVersions(compareIds[0], compareIds[1]));
    } catch (err) {
      fail(err, "Falha ao comparar.");
    } finally {
      setBusy(false);
    }
  }

  const rows = treeOrder(versions);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <input
          type="text"
          placeholder="Nome da versão (opcional)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="w-56 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
        />
        <Button onClick={save} disabled={busy || !canSave}>
          Guardar versão
        </Button>
        {!canSave && (
          <span className="text-xs text-gray-400">Gera ou otimiza um horário para o gravar.</span>
        )}
        {compareIds.length === 2 && (
          <Button variant="secondary" onClick={runCompare} disabled={busy}>
            Comparar selecionadas
          </Button>
        )}
      </div>

      {error && <p className="mb-3 text-sm text-red-600">{error}</p>}

      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="min-w-full text-sm">
          <thead className="border-b border-gray-200 bg-gray-50 text-left text-gray-600">
            <tr>
              <th className="px-4 py-2 font-medium">Versão</th>
              <th className="px-4 py-2 font-medium">Tipo</th>
              <th className="px-4 py-2 font-medium">Criada</th>
              <th className="px-4 py-2 font-medium">Métricas</th>
              <th className="px-4 py-2 font-medium">Comparar</th>
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody>
            {rows.map(({ v, depth }) => (
              <tr key={v.id} className="border-b border-gray-100 last:border-0">
                <td className="px-4 py-2 text-gray-800">
                  <span style={{ paddingLeft: depth * 16 }}>
                    {depth > 0 && <span className="text-gray-400">↳ </span>}
                    {v.name ?? `#${v.id}`}
                    {v.observacoes && (
                      <span className="ml-1 text-gray-400" title={v.observacoes}>
                        📝
                      </span>
                    )}
                  </span>
                </td>
                <td className="px-4 py-2 text-gray-600">{KIND_LABEL[v.kind] ?? v.kind}</td>
                <td className="px-4 py-2 whitespace-nowrap text-gray-600">{fmtDate(v.created_at)}</td>
                <td className="px-4 py-2">
                  <Metrics v={v} />
                </td>
                <td className="px-4 py-2">
                  <input
                    type="checkbox"
                    checked={compareIds.includes(v.id)}
                    disabled={!compareIds.includes(v.id) && compareIds.length >= 2}
                    onChange={() => toggleCompare(v.id)}
                  />
                </td>
                <td className="px-4 py-2 text-right whitespace-nowrap">
                  <button onClick={() => load(v)} disabled={busy} className="text-gray-600 hover:underline">
                    Carregar
                  </button>
                  <button onClick={() => branch(v)} disabled={busy} className="ml-3 text-gray-600 hover:underline">
                    Ramificar
                  </button>
                  <button onClick={() => editObs(v)} disabled={busy} className="ml-3 text-gray-600 hover:underline">
                    Obs.
                  </button>
                  {v.kind === "scenario" && (
                    <button
                      onClick={() => setScenarioVersion(v)}
                      disabled={busy}
                      className="ml-3 text-gray-600 hover:underline"
                    >
                      Cenário
                    </button>
                  )}
                  <button onClick={() => remove(v)} disabled={busy} className="ml-3 text-red-600 hover:underline">
                    Apagar
                  </button>
                </td>
              </tr>
            ))}
            {versions.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-gray-400">
                  Sem versões guardadas. Gera um horário e grava-o como versão.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {comparison && (
        <div className="mt-6">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-gray-800">Comparação</h3>
            <button
              onClick={() => setComparison(null)}
              className="text-sm text-gray-600 hover:underline"
            >
              Fechar comparação
            </button>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            {[comparison.left, comparison.right].map((side) => (
              <div key={side.version.id} className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-gray-900">
                    {side.version.name ?? `#${side.version.id}`}
                  </span>
                  <Metrics v={side.version} />
                </div>
                <TimetableGrid entries={side.entries} />
              </div>
            ))}
          </div>
        </div>
      )}

      {scenarioVersion && (
        <ScenarioDialog
          version={scenarioVersion}
          rooms={rooms}
          instructors={instructors}
          iterations={iterations}
          onResolved={() => {
            reload();
            onActiveChanged();
          }}
          onClose={() => setScenarioVersion(null)}
        />
      )}
    </div>
  );
}
