"use client";

// Gestão de cursos: duração (anos) e, por ano, regime (diurno/pós-laboral), sábado e turnos.
// (Passo 1a — a configuração ainda não é aplicada à geração; isso vem a seguir.)

import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Programme, type ProgrammeYear } from "@/lib/api";
import { Button } from "./ui";

const PERIODS = [
  { value: "diurno", label: "Diurno" },
  { value: "pos_laboral", label: "Pós-laboral" },
];
const periodLabel = (p: string) => PERIODS.find((x) => x.value === p)?.label ?? p;

interface Draft {
  id: number | null;
  code: string;
  name: string;
  years: number;
}

function Modal({
  title,
  onClose,
  children,
  wide,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  wide?: boolean;
}) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4"
      onClick={onClose}
    >
      <div
        className={`w-full ${wide ? "max-w-2xl" : "max-w-md"} rounded-xl bg-white p-6 shadow-lg`}
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="mb-4 text-lg font-semibold text-gray-900">{title}</h3>
        {children}
      </div>
    </div>
  );
}

const inputClass =
  "mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none";

export function ProgrammeManager({ problemId }: { problemId: number }) {
  const [programmes, setProgrammes] = useState<Programme[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [yearsOf, setYearsOf] = useState<Programme | null>(null);
  const [draftYears, setDraftYears] = useState<ProgrammeYear[]>([]);

  const reload = useCallback(() => {
    api
      .programmes(problemId)
      .then(setProgrammes)
      .catch(() => setError("Falha ao carregar os cursos."));
  }, [problemId]);

  useEffect(() => {
    reload();
  }, [reload]);

  const fail = (err: unknown, fallback: string) =>
    setError(err instanceof ApiError ? err.message : fallback);

  async function save() {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      const data = { code: draft.code.trim(), name: draft.name.trim(), years: draft.years };
      if (draft.id) await api.updateProgramme(draft.id, data);
      else await api.createProgramme(problemId, data);
      setDraft(null);
      reload();
    } catch (err) {
      fail(err, "Falha ao guardar o curso.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(p: Programme) {
    if (!window.confirm(`Apagar o curso ${p.code}?`)) return;
    try {
      await api.deleteProgramme(p.id);
      reload();
    } catch (err) {
      fail(err, "Falha ao apagar.");
    }
  }

  function openYears(p: Programme) {
    const byYear = new Map(p.year_config.map((y) => [y.year, y]));
    const rows: ProgrammeYear[] = [];
    for (let y = 1; y <= p.years; y++) {
      rows.push(
        byYear.get(y) ?? {
          year: y,
          period: "diurno",
          saturday: false,
          num_turnos: 1,
          turno_size: 30,
          semanas_letivas: 13,
        },
      );
    }
    setDraftYears(rows);
    setYearsOf(p);
  }

  async function saveYears() {
    if (!yearsOf) return;
    setBusy(true);
    setError(null);
    try {
      await api.setProgrammeYears(yearsOf.id, draftYears);
      setYearsOf(null);
      reload();
    } catch (err) {
      fail(err, "Falha ao guardar a configuração dos anos.");
    } finally {
      setBusy(false);
    }
  }

  const updYear = (i: number, patch: Partial<ProgrammeYear>) =>
    setDraftYears(draftYears.map((y, j) => (j === i ? { ...y, ...patch } : y)));

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <span className="text-sm text-gray-500">{programmes.length} cursos</span>
        <Button onClick={() => setDraft({ id: null, code: "", name: "", years: 3 })}>
          Adicionar curso
        </Button>
      </div>

      {error && !draft && !yearsOf && <p className="mb-3 text-sm text-red-600">{error}</p>}

      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="min-w-full text-sm">
          <thead className="border-b border-gray-200 bg-gray-50 text-left text-gray-600">
            <tr>
              <th className="px-4 py-2 font-medium">Código</th>
              <th className="px-4 py-2 font-medium">Nome</th>
              <th className="px-4 py-2 font-medium">Duração</th>
              <th className="px-4 py-2 font-medium">Anos</th>
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody>
            {programmes.map((p) => (
              <tr key={p.id} className="border-b border-gray-100 last:border-0">
                <td className="px-4 py-2 font-mono text-gray-800">{p.code}</td>
                <td className="px-4 py-2 text-gray-800">{p.name}</td>
                <td className="px-4 py-2 text-gray-800">{p.years} anos</td>
                <td className="px-4 py-2 text-gray-600">
                  {p.year_config
                    .map((y) => `${y.year}º: ${periodLabel(y.period)}${y.saturday ? " +Sáb" : ""}`)
                    .join(" · ")}
                </td>
                <td className="px-4 py-2 text-right whitespace-nowrap">
                  <button onClick={() => openYears(p)} className="text-gray-600 hover:underline">
                    Config. anos
                  </button>
                  <button
                    onClick={() => setDraft({ id: p.id, code: p.code, name: p.name, years: p.years })}
                    className="ml-3 text-gray-600 hover:underline"
                  >
                    Editar
                  </button>
                  <button onClick={() => remove(p)} className="ml-3 text-red-600 hover:underline">
                    Apagar
                  </button>
                </td>
              </tr>
            ))}
            {programmes.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-gray-400">
                  Sem cursos.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {draft && (
        <Modal title={draft.id ? "Editar curso" : "Novo curso"} onClose={() => setDraft(null)}>
          <div className="space-y-3">
            <div>
              <label className="block text-sm font-medium text-gray-700">Código</label>
              <input
                value={draft.code}
                onChange={(e) => setDraft({ ...draft, code: e.target.value })}
                className={inputClass}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Nome</label>
              <input
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                className={inputClass}
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Duração (anos)</label>
              <input
                type="number"
                min={1}
                max={10}
                value={draft.years}
                onChange={(e) =>
                  setDraft({ ...draft, years: Math.max(1, Number(e.target.value)) })
                }
                className={inputClass}
              />
            </div>
            {error && <p className="text-sm text-red-600">{error}</p>}
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setDraft(null)}>
                Cancelar
              </Button>
              <Button onClick={save} disabled={busy}>
                Guardar
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {yearsOf && (
        <Modal title={`Anos — ${yearsOf.code}`} onClose={() => setYearsOf(null)} wide>
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="text-left text-gray-600">
                <tr>
                  <th className="px-2 py-1 font-medium">Ano</th>
                  <th className="px-2 py-1 font-medium">Regime</th>
                  <th className="px-2 py-1 font-medium">Sábado</th>
                  <th className="px-2 py-1 font-medium">Nº turnos</th>
                  <th className="px-2 py-1 font-medium">Dimensão/turno</th>
                  <th className="px-2 py-1 font-medium">Semanas letivas</th>
                </tr>
              </thead>
              <tbody>
                {draftYears.map((y, i) => (
                  <tr key={y.year}>
                    <td className="px-2 py-1 font-medium text-gray-800">{y.year}º</td>
                    <td className="px-2 py-1">
                      <select
                        value={y.period}
                        onChange={(e) => updYear(i, { period: e.target.value })}
                        className="rounded-md border border-gray-300 px-2 py-1"
                      >
                        {PERIODS.map((p) => (
                          <option key={p.value} value={p.value}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-2 py-1 text-center">
                      <input
                        type="checkbox"
                        checked={y.saturday}
                        onChange={(e) => updYear(i, { saturday: e.target.checked })}
                      />
                    </td>
                    <td className="px-2 py-1">
                      <input
                        type="number"
                        min={1}
                        value={y.num_turnos}
                        onChange={(e) => updYear(i, { num_turnos: Math.max(1, Number(e.target.value)) })}
                        className="w-20 rounded-md border border-gray-300 px-2 py-1"
                      />
                    </td>
                    <td className="px-2 py-1">
                      <input
                        type="number"
                        min={1}
                        value={y.turno_size}
                        onChange={(e) => updYear(i, { turno_size: Math.max(1, Number(e.target.value)) })}
                        className="w-24 rounded-md border border-gray-300 px-2 py-1"
                      />
                    </td>
                    <td className="px-2 py-1">
                      <input
                        type="number"
                        min={1}
                        value={y.semanas_letivas}
                        onChange={(e) =>
                          updYear(i, { semanas_letivas: Math.max(1, Number(e.target.value)) })
                        }
                        className="w-24 rounded-md border border-gray-300 px-2 py-1"
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setYearsOf(null)}>
              Cancelar
            </Button>
            <Button onClick={saveYears} disabled={busy}>
              Guardar anos
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
