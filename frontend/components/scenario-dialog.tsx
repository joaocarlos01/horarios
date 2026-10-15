"use client";

// Editor de um cenário "e-se": marca recursos indisponíveis (sala/docente num
// intervalo de um dia) e re-gera o horário sob essas condições, para comparar com a base.

import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  type Instructor,
  type Room,
  type ScenarioChange,
  type Version,
} from "@/lib/api";
import { Button } from "./ui";

const DAYS: { value: number; label: string }[] = [
  { value: 1, label: "Segunda" },
  { value: 2, label: "Terça" },
  { value: 3, label: "Quarta" },
  { value: 4, label: "Quinta" },
  { value: 5, label: "Sexta" },
  { value: 6, label: "Sábado" },
  { value: 7, label: "Domingo" },
];

const KINDS = [
  { value: "room_unavailable", label: "Sala indisponível" },
  { value: "instructor_unavailable", label: "Docente indisponível" },
];

const dayLabel = (d: number) => DAYS.find((x) => x.value === d)?.label ?? String(d);

const inputClass =
  "mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none";

export function ScenarioDialog({
  version,
  rooms,
  instructors,
  iterations,
  onResolved,
  onClose,
}: {
  version: Version;
  rooms: Room[];
  instructors: Instructor[];
  iterations: number;
  onResolved: () => void;
  onClose: () => void;
}) {
  const [changes, setChanges] = useState<ScenarioChange[]>([]);
  const [kind, setKind] = useState("room_unavailable");
  const [target, setTarget] = useState("");
  const [day, setDay] = useState(1);
  const [start, setStart] = useState("08:00");
  const [end, setEnd] = useState("23:00");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resolved, setResolved] = useState<string | null>(null);

  const targets = kind === "room_unavailable" ? rooms : instructors;
  const nameOf = (k: string, code: string) => {
    const list = k === "room_unavailable" ? rooms : instructors;
    return list.find((x) => x.code === code)?.name ?? code;
  };

  const reload = useCallback(() => {
    api
      .scenarioChanges(version.id)
      .then(setChanges)
      .catch(() => setError("Falha ao carregar as alterações."));
  }, [version.id]);

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    const list = kind === "room_unavailable" ? rooms : instructors;
    setTarget(list[0]?.code ?? "");
  }, [kind, rooms, instructors]);

  const fail = (err: unknown, fallback: string) =>
    setError(err instanceof ApiError ? err.message : fallback);

  async function add() {
    if (!target) {
      setError("Escolhe o recurso.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.addScenarioChange(version.id, { kind, target, day, start, end });
      reload();
    } catch (err) {
      fail(err, "Falha ao adicionar a alteração.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteScenarioChange(id);
      reload();
    } catch (err) {
      fail(err, "Falha ao remover.");
    } finally {
      setBusy(false);
    }
  }

  async function resolve() {
    setBusy(true);
    setError(null);
    setResolved(null);
    try {
      const r = await api.resolveScenario(version.id, iterations);
      setResolved(
        `Re-gerado: ${r.placed}/${r.total} colocadas · ${r.hard_violations} violações rígidas.`,
      );
      onResolved();
    } catch (err) {
      fail(err, "Falha ao re-resolver o cenário.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-xl bg-white p-6 shadow-lg"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="text-lg font-semibold text-gray-900">
          Cenário — {version.name ?? `#${version.id}`}
        </h3>
        <p className="mb-4 text-sm text-gray-500">
          Marca recursos indisponíveis e re-gera o horário sob essas condições.
        </p>

        {/* Alterações atuais */}
        {changes.length === 0 ? (
          <p className="text-sm text-gray-400">Sem alterações — o cenário é igual à base.</p>
        ) : (
          <ul className="space-y-1">
            {changes.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-2 text-sm text-gray-700">
                <span>
                  {c.kind === "room_unavailable" ? "Sala" : "Docente"}{" "}
                  <strong>{nameOf(c.kind, c.target)}</strong> indisponível {dayLabel(c.day)}{" "}
                  {c.start}–{c.end}
                </span>
                <button
                  onClick={() => remove(c.id)}
                  disabled={busy}
                  className="text-red-600 hover:underline"
                >
                  Remover
                </button>
              </li>
            ))}
          </ul>
        )}

        {/* Adicionar alteração */}
        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-gray-100 pt-4">
          <div>
            <label className="block text-sm font-medium text-gray-700">Tipo</label>
            <select value={kind} onChange={(e) => setKind(e.target.value)} className={inputClass}>
              {KINDS.map((k) => (
                <option key={k.value} value={k.value}>
                  {k.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700">Recurso</label>
            <select value={target} onChange={(e) => setTarget(e.target.value)} className={inputClass}>
              {targets.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.name} ({t.code})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700">Dia</label>
            <select value={day} onChange={(e) => setDay(Number(e.target.value))} className={inputClass}>
              {DAYS.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex gap-2">
            <div className="flex-1">
              <label className="block text-sm font-medium text-gray-700">Início</label>
              <input type="time" value={start} onChange={(e) => setStart(e.target.value)} className={inputClass} />
            </div>
            <div className="flex-1">
              <label className="block text-sm font-medium text-gray-700">Fim</label>
              <input type="time" value={end} onChange={(e) => setEnd(e.target.value)} className={inputClass} />
            </div>
          </div>
        </div>
        <div className="mt-3">
          <Button variant="secondary" onClick={add} disabled={busy}>
            Adicionar alteração
          </Button>
        </div>

        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
        {resolved && <p className="mt-3 text-sm text-green-600">{resolved}</p>}

        <div className="mt-6 flex justify-between gap-2">
          <Button onClick={resolve} disabled={busy}>
            Re-resolver cenário
          </Button>
          <Button variant="secondary" onClick={onClose}>
            Fechar
          </Button>
        </div>
      </div>
    </div>
  );
}
