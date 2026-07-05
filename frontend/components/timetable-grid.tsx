"use client";

// Grelha do horário: colunas por dia, sessões empilhadas por hora. Com filtro por texto.

import { useMemo, useState } from "react";
import type { TimetableEntry } from "@/lib/api";
import { Badge } from "./ui";

function SessionCard({ entry }: { entry: TimetableEntry }) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs text-gray-500">
          {entry.start}–{entry.end}
        </span>
        {entry.online && <Badge tone="blue">online</Badge>}
      </div>
      <p className="mt-1 font-medium text-gray-900">{entry.course}</p>
      <p className="text-xs text-gray-500">
        {entry.room} · {entry.instructor}
      </p>
      {entry.groups.length > 0 && (
        <p className="mt-1 text-xs text-gray-400">{entry.groups.join(", ")}</p>
      )}
    </div>
  );
}

export function TimetableGrid({ entries }: { entries: TimetableEntry[] }) {
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((e) =>
      [e.course, e.instructor, e.room, ...e.groups].some((v) => v.toLowerCase().includes(q)),
    );
  }, [entries, query]);

  const days = useMemo(() => {
    const map = new Map<number, { label: string; items: TimetableEntry[] }>();
    for (const e of filtered) {
      const day = map.get(e.day_index) ?? { label: e.day, items: [] };
      day.items.push(e);
      map.set(e.day_index, day);
    }
    return [...map.entries()]
      .sort((a, b) => a[0] - b[0])
      .map(([, day]) => ({
        ...day,
        items: day.items.sort((a, b) => a.start.localeCompare(b.start)),
      }));
  }, [filtered]);

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="text"
          placeholder="Filtrar por disciplina, docente, sala ou turma…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="w-full max-w-md rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
        />
        <span className="text-sm text-gray-500">{filtered.length} sessões</span>
      </div>

      {days.length === 0 ? (
        <p className="text-sm text-gray-500">Nenhuma sessão corresponde ao filtro.</p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {days.map((day) => (
            <div key={day.label}>
              <h3 className="mb-2 text-sm font-semibold text-gray-900">{day.label}</h3>
              <div className="space-y-2">
                {day.items.map((e) => (
                  <SessionCard key={e.event_id} entry={e} />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
