"use client";

// Grelha do horário: colunas por dia, sessões empilhadas por hora.
// Filtros combináveis: Curso, Ano, Turno, Docente e Sala (dropdowns) + pesquisa livre por texto.
// O filtro de Turno mostra as aulas desse turno E as comuns (ano inteiro).

import { useMemo, useState } from "react";
import type { TimetableEntry } from "@/lib/api";
import { Badge } from "./ui";

function SessionCard({
  entry,
  onEdit,
}: {
  entry: TimetableEntry;
  onEdit?: (entry: TimetableEntry) => void;
}) {
  const meta = [entry.programme, ...entry.groups].filter(Boolean).join(" · ");
  const className =
    "block w-full rounded-lg border border-gray-200 bg-white p-3 text-left text-sm" +
    (onEdit ? " cursor-pointer transition-colors hover:border-gray-400 hover:bg-gray-50" : "");
  const body = (
    <>
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs text-gray-500">
          {entry.start}–{entry.end}
        </span>
        <span className="flex items-center gap-1">
          {entry.turno != null && <Badge tone="amber">Turno {entry.turno}</Badge>}
          {entry.online && <Badge tone="blue">online</Badge>}
        </span>
      </div>
      <p className="mt-1 font-medium text-gray-900">{entry.course}</p>
      <p className="text-xs text-gray-500">
        {entry.room} · {entry.instructor}
      </p>
      {meta && <p className="mt-1 text-xs text-gray-400">{meta}</p>}
    </>
  );
  return onEdit ? (
    <button type="button" onClick={() => onEdit(entry)} className={className}>
      {body}
    </button>
  ) : (
    <div className={className}>{body}</div>
  );
}

function uniqueSorted(values: string[]): string[] {
  return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt"));
}

function FilterSelect({
  value,
  onChange,
  options,
  allLabel,
}: {
  value: string;
  onChange: (value: string) => void;
  options: string[];
  allLabel: string;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
    >
      <option value="">{allLabel}</option>
      {options.map((o) => (
        <option key={o} value={o}>
          {o}
        </option>
      ))}
    </select>
  );
}

export function TimetableGrid({
  entries,
  onEdit,
}: {
  entries: TimetableEntry[];
  onEdit?: (entry: TimetableEntry) => void;
}) {
  const [query, setQuery] = useState("");
  const [programme, setProgramme] = useState("");
  const [year, setYear] = useState("");
  const [turno, setTurno] = useState("");
  const [instructor, setInstructor] = useState("");
  const [room, setRoom] = useState("");

  const options = useMemo(
    () => ({
      programmes: uniqueSorted(entries.map((e) => e.programme)),
      years: [...new Set(entries.map((e) => e.year).filter((y): y is number => y != null))].sort(
        (a, b) => a - b,
      ),
      turnos: [...new Set(entries.map((e) => e.turno).filter((t): t is number => t != null))].sort(
        (a, b) => a - b,
      ),
      instructors: uniqueSorted(entries.map((e) => e.instructor)),
      rooms: uniqueSorted(entries.map((e) => e.room)),
    }),
    [entries],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return entries.filter((e) => {
      if (programme && e.programme !== programme) return false;
      if (year && e.year !== Number(year)) return false;
      // Turno N = o que um aluno desse turno vê: as suas aulas + as comuns (turno nulo).
      if (turno && e.turno != null && e.turno !== Number(turno)) return false;
      if (instructor && e.instructor !== instructor) return false;
      if (room && e.room !== room) return false;
      if (
        q &&
        ![e.course, e.instructor, e.room, e.programme, ...e.groups].some((v) =>
          v.toLowerCase().includes(q),
        )
      ) {
        return false;
      }
      return true;
    });
  }, [entries, query, programme, year, turno, instructor, room]);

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

  const hasFilters = Boolean(query || programme || year || turno || instructor || room);

  function clearFilters() {
    setQuery("");
    setProgramme("");
    setYear("");
    setTurno("");
    setInstructor("");
    setRoom("");
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <FilterSelect
          value={programme}
          onChange={setProgramme}
          options={options.programmes}
          allLabel="Todos os cursos"
        />
        {options.years.length > 0 && (
          <select
            value={year}
            onChange={(e) => setYear(e.target.value)}
            className="rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
          >
            <option value="">Todos os anos</option>
            {options.years.map((y) => (
              <option key={y} value={String(y)}>
                {y}º ano
              </option>
            ))}
          </select>
        )}
        {options.turnos.length > 0 && (
          <select
            value={turno}
            onChange={(e) => setTurno(e.target.value)}
            className="rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
          >
            <option value="">Todos os turnos</option>
            {options.turnos.map((t) => (
              <option key={t} value={String(t)}>
                Turno {t}
              </option>
            ))}
          </select>
        )}
        <FilterSelect
          value={instructor}
          onChange={setInstructor}
          options={options.instructors}
          allLabel="Todos os docentes"
        />
        <FilterSelect
          value={room}
          onChange={setRoom}
          options={options.rooms}
          allLabel="Todas as salas"
        />
        <input
          type="text"
          placeholder="Pesquisar…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="min-w-40 flex-1 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
        />
        <span className="text-sm text-gray-500">{filtered.length} sessões</span>
        {hasFilters && (
          <button
            onClick={clearFilters}
            className="text-sm text-gray-500 underline hover:text-gray-700"
          >
            Limpar
          </button>
        )}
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
                  <SessionCard key={e.event_id} entry={e} onEdit={onEdit} />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
