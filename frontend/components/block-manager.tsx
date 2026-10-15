"use client";

// Gestão dos blocos de tipologia de uma disciplina (T / TP / P / PL).
// Cada bloco tem docente, carga total (empacotada em sessões pelo backend), online e,
// opcionalmente, desdobramento em turnos (nº de turnos + um docente por turno). A audiência é
// a coorte do ano; os turnos repartem-na em subgrupos consistentes no motor.

import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Block, type Course, type Group, type Instructor } from "@/lib/api";
import { Button } from "./ui";

const KINDS = [
  { value: "T", label: "Teórica (T)" },
  { value: "TP", label: "Teórico-prática (TP)" },
  { value: "P", label: "Prática (P)" },
  { value: "PL", label: "Laboratorial (PL)" },
] as const;

const kindLabel = (k: string) => KINDS.find((x) => x.value === k)?.label ?? k;
const fmtMinutes = (m: number) => (m % 60 === 0 ? `${m / 60}h` : `${Math.floor(m / 60)}h${m % 60}`);

interface Draft {
  id: number | null;
  kind: string;
  instructor_code: string;
  hours: string;
  num_turnos: string;
  turno_instructors: string[];
  online: boolean;
  extra_features: string;
}

function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
}) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-xl bg-white p-6 shadow-lg"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="mb-4 text-lg font-semibold text-gray-900">{title}</h3>
        {children}
      </div>
    </div>
  );
}

const selectClass =
  "mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none";

export function BlockManager({
  course,
  instructors,
}: {
  course: Course;
  instructors: Instructor[];
  groups: Group[];
}) {
  const [blocks, setBlocks] = useState<Block[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(() => {
    setLoading(true);
    api
      .blocks(course.id)
      .then(setBlocks)
      .catch(() => setError("Falha ao carregar os blocos."))
      .finally(() => setLoading(false));
  }, [course.id]);

  useEffect(() => {
    reload();
  }, [reload]);

  const instructorName = (code: string | null) =>
    code ? (instructors.find((i) => i.code === code)?.name ?? code) : "—";

  function startNew() {
    setError(null);
    setDraft({
      id: null,
      kind: "TP",
      instructor_code: course.instructor_code ?? instructors[0]?.code ?? "",
      hours: "26",
      num_turnos: "1",
      turno_instructors: [],
      online: false,
      extra_features: "",
    });
  }

  function startEdit(b: Block) {
    setError(null);
    setDraft({
      id: b.id,
      kind: b.kind,
      instructor_code: b.instructor_code ?? course.instructor_code ?? "",
      hours: String(b.period_total_minutes / 60),
      num_turnos: String(b.num_turnos || 1),
      turno_instructors: b.turno_instructors.map((x) => x ?? ""),
      online: b.online,
      extra_features: b.required_features.filter((f) => f !== "laboratorio").join(", "),
    });
  }

  const nTurnos = (d: Draft) => Math.max(1, Math.round(Number(d.num_turnos) || 1));

  async function submit() {
    if (!draft) return;
    setError(null);
    const hours = Number(draft.hours.replace(",", "."));
    if (!hours || hours <= 0) {
      setError("Indica uma carga total do período válida (em horas).");
      return;
    }
    const n = nTurnos(draft);
    const data = {
      kind: draft.kind,
      instructor_code: draft.instructor_code || null,
      period_total_minutes: Math.round(hours * 60),
      turno: null,
      online: draft.online,
      extra_features: draft.extra_features
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      num_turnos: n,
      turno_instructors:
        n >= 2 ? Array.from({ length: n }, (_, k) => draft.turno_instructors[k] || null) : [],
    };
    try {
      if (draft.id) await api.updateBlock(draft.id, data);
      else await api.createBlock(course.id, data);
      setDraft(null);
      reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao guardar o bloco.");
    }
  }

  async function del(b: Block) {
    if (!window.confirm("Apagar este bloco?")) return;
    try {
      await api.deleteBlock(b.id);
      reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao apagar.");
    }
  }

  const set = (patch: Partial<Draft>) => draft && setDraft({ ...draft, ...patch });

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <span className="text-sm text-gray-500">
          {blocks.length} bloco(s) — {course.code} · {course.name}
          {course.enrollment !== null ? ` · ${course.enrollment} inscritos` : ""}
        </span>
        <Button onClick={startNew}>Adicionar bloco</Button>
      </div>

      {error && !draft && <p className="mb-3 text-sm text-red-600">{error}</p>}

      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="min-w-full text-sm">
          <thead className="border-b border-gray-200 bg-gray-50 text-left text-gray-600">
            <tr>
              <th className="px-4 py-2 font-medium">Tipo</th>
              <th className="px-4 py-2 font-medium">Docente</th>
              <th className="px-4 py-2 font-medium">Sessões</th>
              <th className="px-4 py-2 font-medium">Carga período</th>
              <th className="px-4 py-2 font-medium">Turnos</th>
              <th className="px-4 py-2 font-medium">Online</th>
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody>
            {blocks.map((b) => (
              <tr key={b.id} className="border-b border-gray-100 last:border-0">
                <td className="px-4 py-2 text-gray-800">{kindLabel(b.kind)}</td>
                <td className="px-4 py-2 text-gray-800">
                  {b.num_turnos > 1
                    ? b.turno_instructors.map((c) => instructorName(c)).join(" / ")
                    : instructorName(b.instructor_code)}
                </td>
                <td className="px-4 py-2 text-gray-800">
                  {b.session_minutes.map(fmtMinutes).join(" + ") || "—"}
                </td>
                <td className="px-4 py-2 text-gray-800">{fmtMinutes(b.period_total_minutes)}</td>
                <td className="px-4 py-2 text-gray-800">
                  {b.num_turnos > 1 ? `${b.num_turnos} turnos` : "Comum"}
                </td>
                <td className="px-4 py-2 text-gray-800">{b.online ? "Sim" : "Não"}</td>
                <td className="px-4 py-2 text-right whitespace-nowrap">
                  <button onClick={() => startEdit(b)} className="text-gray-600 hover:underline">
                    Editar
                  </button>
                  <button onClick={() => del(b)} className="ml-3 text-red-600 hover:underline">
                    Apagar
                  </button>
                </td>
              </tr>
            ))}
            {!loading && blocks.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-gray-400">
                  Sem blocos. Uma disciplina sem blocos é tratada como Teórica presencial (default).
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {draft && (
        <Modal title={draft.id ? "Editar bloco" : "Novo bloco"} onClose={() => setDraft(null)}>
          <div className="space-y-3">
            <div>
              <label className="block text-sm font-medium text-gray-700">Tipo</label>
              <select
                value={draft.kind}
                onChange={(e) => set({ kind: e.target.value })}
                className={selectClass}
              >
                {KINDS.map((k) => (
                  <option key={k.value} value={k.value}>
                    {k.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700">
                Carga total do período (horas)
              </label>
              <input
                type="number"
                min={1}
                step={0.5}
                value={draft.hours}
                onChange={(e) => set({ hours: e.target.value })}
                className={selectClass}
              />
              <p className="mt-1 text-xs text-gray-500">
                Convertida em carga semanal (÷ semanas letivas) e dividida no menor número de
                sessões (1h a 2h30).
              </p>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700">Nº de turnos</label>
              <input
                type="number"
                min={1}
                step={1}
                value={draft.num_turnos}
                onChange={(e) => set({ num_turnos: e.target.value })}
                className={selectClass}
              />
              <p className="mt-1 text-xs text-gray-500">
                1 = comum (ano inteiro). ≥2 = desdobrado; mesmo docente → turnos em horas
                diferentes, docentes diferentes → podem ser em paralelo.
              </p>
            </div>

            {nTurnos(draft) >= 2 ? (
              <div className="space-y-2">
                {Array.from({ length: nTurnos(draft) }, (_, k) => (
                  <div key={k}>
                    <label className="block text-sm font-medium text-gray-700">
                      Docente turno {k + 1}
                    </label>
                    <select
                      value={draft.turno_instructors[k] ?? ""}
                      onChange={(e) => {
                        const arr = [...draft.turno_instructors];
                        arr[k] = e.target.value;
                        set({ turno_instructors: arr });
                      }}
                      className={selectClass}
                    >
                      <option value="">— a contratar —</option>
                      {instructors.map((i) => (
                        <option key={i.code} value={i.code}>
                          {i.name} ({i.code})
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>
            ) : (
              <div>
                <label className="block text-sm font-medium text-gray-700">Docente</label>
                <select
                  value={draft.instructor_code}
                  onChange={(e) => set({ instructor_code: e.target.value })}
                  className={selectClass}
                >
                  <option value="">— a contratar —</option>
                  {instructors.map((i) => (
                    <option key={i.code} value={i.code}>
                      {i.name} ({i.code})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label className="block text-sm font-medium text-gray-700">
                Features extra (por vírgula)
              </label>
              <input
                type="text"
                value={draft.extra_features}
                onChange={(e) => set({ extra_features: e.target.value })}
                className={selectClass}
              />
              {draft.kind === "PL" && (
                <p className="mt-1 text-xs text-gray-500">PL exige laboratório automaticamente.</p>
              )}
            </div>

            <label className="flex items-center gap-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={draft.online}
                onChange={(e) => set({ online: e.target.checked })}
              />
              Online
            </label>

            {error && <p className="text-sm text-red-600">{error}</p>}

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setDraft(null)}>
                Cancelar
              </Button>
              <Button onClick={submit}>Guardar</Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
