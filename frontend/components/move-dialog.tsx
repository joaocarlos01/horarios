"use client";

// Diálogo de edição de uma sessão: mover (novo dia/hora/sala) ou remover do horário.
// Mostra os conflitos que a mudança introduz (validação, sem auto-reparo).

import { useState } from "react";
import { api, ApiError, type Conflict, type Room, type TimetableEntry } from "@/lib/api";
import { Badge, Button } from "./ui";

const DAYS: { value: number; label: string }[] = [
  { value: 1, label: "Segunda" },
  { value: 2, label: "Terça" },
  { value: 3, label: "Quarta" },
  { value: 4, label: "Quinta" },
  { value: 5, label: "Sexta" },
  { value: 6, label: "Sábado" },
  { value: 7, label: "Domingo" },
];

const inputClass =
  "mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none";

export function MoveDialog({
  entry,
  rooms,
  onMoved,
  onClose,
}: {
  entry: TimetableEntry;
  rooms: Room[];
  onMoved: () => void;
  onClose: () => void;
}) {
  const [day, setDay] = useState(entry.day_index);
  const [start, setStart] = useState(entry.start);
  const [roomCode, setRoomCode] = useState(
    rooms.find((r) => r.name === entry.room)?.code ?? rooms[0]?.code ?? "",
  );
  const [conflicts, setConflicts] = useState<Conflict[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function move() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.moveEvent(entry.event_id, day, start, roomCode);
      setConflicts(r.conflicts);
      onMoved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao mover a sessão.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm("Remover esta sessão do horário?")) return;
    setBusy(true);
    setError(null);
    try {
      await api.unassignEvent(entry.event_id);
      onMoved();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao remover.");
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
        className="w-full max-w-md rounded-xl bg-white p-6 shadow-lg"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="text-lg font-semibold text-gray-900">{entry.course}</h3>
        <p className="mb-4 text-sm text-gray-500">
          {entry.day} {entry.start}–{entry.end} · {entry.room} · {entry.instructor}
        </p>

        <div className="space-y-3">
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
          <div>
            <label className="block text-sm font-medium text-gray-700">Início</label>
            <input
              type="time"
              value={start}
              onChange={(e) => setStart(e.target.value)}
              className={inputClass}
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700">Sala</label>
            <select
              value={roomCode}
              onChange={(e) => setRoomCode(e.target.value)}
              className={inputClass}
            >
              {rooms.map((r) => (
                <option key={r.code} value={r.code}>
                  {r.name} ({r.code})
                </option>
              ))}
            </select>
          </div>
        </div>

        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}

        {conflicts !== null && (
          <div className="mt-4 rounded-lg border border-gray-200 p-3">
            {conflicts.length === 0 ? (
              <p className="text-sm text-green-600">Movido sem conflitos ✓</p>
            ) : (
              <>
                <p className="mb-2 text-sm font-medium text-gray-800">
                  {conflicts.length} conflito(s) introduzido(s):
                </p>
                <ul className="space-y-1">
                  {conflicts.map((c, i) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-gray-700">
                      <Badge tone={c.severity === "hard" ? "red" : "gray"}>
                        {c.severity === "hard" ? "rígida" : "soft"}
                      </Badge>
                      <span>{c.message}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}

        <div className="mt-6 flex justify-between gap-2">
          <Button variant="secondary" onClick={remove} disabled={busy}>
            Remover
          </Button>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={onClose}>
              Fechar
            </Button>
            <Button onClick={move} disabled={busy}>
              Mover
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
