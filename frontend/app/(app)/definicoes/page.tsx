"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  type AcademicBreak,
  type DailyLimit,
  type OnlineDay,
  type Problem,
  type ShiftWindow,
} from "@/lib/api";
import { Button, Card } from "@/components/ui";
import { DEFAULT_ITERATIONS, MIN_ITERATIONS, getIterations, setIterations } from "@/lib/settings";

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
  "rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none";

export default function DefinicoesPage() {
  const [iterations, setIter] = useState(DEFAULT_ITERATIONS);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setIter(getIterations());
  }, []);

  function save() {
    setIterations(iterations);
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2000);
  }

  // --- Configuração por instância (janelas de turno + dias online) ---
  const [problems, setProblems] = useState<Problem[]>([]);
  const [pid, setPid] = useState<number | null>(null);
  const [windows, setWindows] = useState<ShiftWindow[]>([]);
  const [days, setDays] = useState<OnlineDay[]>([]);
  const [semesterStart, setSemesterStart] = useState<string>("");
  const [ignoreHolidays, setIgnoreHolidays] = useState<boolean>(true);
  const [breaks, setBreaks] = useState<AcademicBreak[]>([]);
  const [dailyLimits, setDailyLimits] = useState<DailyLimit[]>([]);
  const [cfgBusy, setCfgBusy] = useState(false);
  const [cfgSaved, setCfgSaved] = useState(false);
  const [cfgError, setCfgError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listProblems()
      .then(setProblems)
      .catch(() => setCfgError("Não foi possível ligar ao servidor."));
  }, []);

  const loadConfig = useCallback((id: number) => {
    setCfgBusy(true);
    setCfgError(null);
    api
      .config(id)
      .then((c) => {
        setWindows(c.shift_windows);
        setDays(c.online_days);
        setSemesterStart(c.semester_start ?? "");
        setIgnoreHolidays(c.ignore_holidays);
        setBreaks(c.breaks);
        setDailyLimits(c.daily_limits);
        setPid(id);
      })
      .catch(() => setCfgError("Falha ao carregar a configuração."))
      .finally(() => setCfgBusy(false));
  }, []);

  async function saveConfig() {
    if (pid === null) return;
    setCfgError(null);
    setCfgBusy(true);
    try {
      const clean = {
        shift_windows: windows.filter((w) => w.shift.trim() && w.start && w.end),
        online_days: days.filter((d) => d.programme.trim()),
        semester_start: semesterStart || null,
        ignore_holidays: ignoreHolidays,
        breaks: breaks.filter((b) => b.label.trim() && b.start && b.end),
        daily_limits: dailyLimits,
      };
      const c = await api.setConfig(pid, clean);
      setWindows(c.shift_windows);
      setDays(c.online_days);
      setSemesterStart(c.semester_start ?? "");
      setIgnoreHolidays(c.ignore_holidays);
      setBreaks(c.breaks);
      setDailyLimits(c.daily_limits);
      setCfgSaved(true);
      window.setTimeout(() => setCfgSaved(false), 2000);
    } catch (err) {
      setCfgError(err instanceof ApiError ? err.message : "Falha ao guardar a configuração.");
    } finally {
      setCfgBusy(false);
    }
  }

  const updWindow = (i: number, patch: Partial<ShiftWindow>) =>
    setWindows(windows.map((w, j) => (j === i ? { ...w, ...patch } : w)));
  const updDay = (i: number, patch: Partial<OnlineDay>) =>
    setDays(days.map((d, j) => (j === i ? { ...d, ...patch } : d)));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-gray-900">Definições</h1>
        <p className="mt-1 text-sm text-gray-500">
          Parâmetros do otimizador e configuração das instâncias.
        </p>
      </div>

      <Card>
        <h2 className="text-base font-semibold text-gray-900">Otimização</h2>
        <p className="mt-1 text-sm text-gray-500">
          Controla a fase de melhoria (Simulated Annealing) usada no botão “Otimizar”.
        </p>

        <div className="mt-4 max-w-xs">
          <label htmlFor="iteracoes" className="block text-sm font-medium text-gray-700">
            Iterações
          </label>
          <input
            id="iteracoes"
            type="number"
            min={MIN_ITERATIONS}
            step={1000}
            value={iterations}
            onChange={(e) => setIter(Math.max(MIN_ITERATIONS, Number(e.target.value)))}
            className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
          />
          <p className="mt-1 text-xs text-gray-500">
            Mais iterações melhoram a qualidade, mas demoram mais. Predefinição: {DEFAULT_ITERATIONS}.
          </p>
        </div>

        <div className="mt-4 flex items-center gap-3">
          <Button onClick={save}>Guardar</Button>
          {saved && <span className="text-sm text-green-600">Guardado ✓</span>}
        </div>
      </Card>

      <Card>
        <h2 className="text-base font-semibold text-gray-900">Configuração da instância</h2>
        <p className="mt-1 text-sm text-gray-500">
          Janelas horárias por turno e dias em que um curso funciona online.
        </p>

        <div className="mt-4">
          <label htmlFor="instancia-cfg" className="block text-sm font-medium text-gray-700">
            Instância
          </label>
          <select
            id="instancia-cfg"
            value={pid ?? ""}
            onChange={(e) => e.target.value && loadConfig(Number(e.target.value))}
            disabled={cfgBusy}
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

        {pid !== null && (
          <>
            {/* Calendário letivo */}
            <div className="mt-6">
              <h3 className="mb-2 text-sm font-semibold text-gray-800">Calendário letivo</h3>
              <div className="flex flex-wrap items-center gap-4">
                <label className="text-sm text-gray-700">
                  Início do semestre
                  <input
                    type="date"
                    value={semesterStart}
                    onChange={(e) => setSemesterStart(e.target.value)}
                    className={`${inputClass} ml-2`}
                  />
                </label>
                <label className="flex items-center gap-2 text-sm text-gray-700">
                  <input
                    type="checkbox"
                    checked={ignoreHolidays}
                    onChange={(e) => setIgnoreHolidays(e.target.checked)}
                  />
                  Ignorar feriados (contam como letivos)
                </label>
              </div>

              <div className="mt-4 mb-2 flex items-center justify-between">
                <h4 className="text-sm font-medium text-gray-700">Interrupções letivas</h4>
                <Button
                  variant="secondary"
                  onClick={() => setBreaks([...breaks, { label: "", start: "", end: "" }])}
                >
                  Adicionar interrupção
                </Button>
              </div>
              {breaks.length === 0 && (
                <p className="text-sm text-gray-400">Sem interrupções (férias, feriados).</p>
              )}
              <div className="space-y-2">
                {breaks.map((b, i) => (
                  <div key={i} className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      placeholder="ex.: Natal"
                      value={b.label}
                      onChange={(e) =>
                        setBreaks(breaks.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))
                      }
                      className={`${inputClass} w-48`}
                    />
                    <input
                      type="date"
                      value={b.start}
                      onChange={(e) =>
                        setBreaks(breaks.map((x, j) => (j === i ? { ...x, start: e.target.value } : x)))
                      }
                      className={inputClass}
                    />
                    <span className="text-gray-400">até</span>
                    <input
                      type="date"
                      value={b.end}
                      onChange={(e) =>
                        setBreaks(breaks.map((x, j) => (j === i ? { ...x, end: e.target.value } : x)))
                      }
                      className={inputClass}
                    />
                    <button
                      onClick={() => setBreaks(breaks.filter((_, j) => j !== i))}
                      className="text-sm text-red-600 hover:underline"
                    >
                      Remover
                    </button>
                  </div>
                ))}
              </div>
            </div>

            {/* Janelas de turno */}
            <div className="mt-6">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-gray-800">Janelas de turno</h3>
                <Button
                  variant="secondary"
                  onClick={() => setWindows([...windows, { shift: "", start: "08:00", end: "19:00" }])}
                >
                  Adicionar janela
                </Button>
              </div>
              {windows.length === 0 && (
                <p className="text-sm text-gray-400">Sem restrições de janela (dia inteiro).</p>
              )}
              <div className="space-y-2">
                {windows.map((w, i) => (
                  <div key={i} className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      placeholder="turno (ex.: diurno)"
                      value={w.shift}
                      onChange={(e) => updWindow(i, { shift: e.target.value })}
                      className={`${inputClass} w-48`}
                    />
                    <input
                      type="time"
                      value={w.start}
                      onChange={(e) => updWindow(i, { start: e.target.value })}
                      className={inputClass}
                    />
                    <span className="text-gray-400">até</span>
                    <input
                      type="time"
                      value={w.end}
                      onChange={(e) => updWindow(i, { end: e.target.value })}
                      className={inputClass}
                    />
                    <button
                      onClick={() => setWindows(windows.filter((_, j) => j !== i))}
                      className="text-sm text-red-600 hover:underline"
                    >
                      Remover
                    </button>
                  </div>
                ))}
              </div>
            </div>

            {/* Dias online */}
            <div className="mt-6">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-gray-800">Dias online por curso</h3>
                <Button
                  variant="secondary"
                  onClick={() => setDays([...days, { programme: "", day: 1 }])}
                >
                  Adicionar dia
                </Button>
              </div>
              {days.length === 0 && (
                <p className="text-sm text-gray-400">Sem dias online definidos.</p>
              )}
              <div className="space-y-2">
                {days.map((d, i) => (
                  <div key={i} className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      placeholder="curso (ex.: MIA)"
                      value={d.programme}
                      onChange={(e) => updDay(i, { programme: e.target.value })}
                      className={`${inputClass} w-48`}
                    />
                    <select
                      value={d.day}
                      onChange={(e) => updDay(i, { day: Number(e.target.value) })}
                      className={inputClass}
                    >
                      {DAYS.map((day) => (
                        <option key={day.value} value={day.value}>
                          {day.label}
                        </option>
                      ))}
                    </select>
                    <button
                      onClick={() => setDays(days.filter((_, j) => j !== i))}
                      className="text-sm text-red-600 hover:underline"
                    >
                      Remover
                    </button>
                  </div>
                ))}
              </div>
            </div>

            {/* Limite de horas de aulas por dia, por curso */}
            <div className="mt-6">
              <h3 className="mb-1 text-sm font-semibold text-gray-800">
                Limite de horas de aulas por dia (por curso)
              </h3>
              <p className="mb-2 text-xs text-gray-500">
                Máximo de horas de aulas que uma turma do curso pode ter num dia. Vazio = sem limite.
              </p>
              {dailyLimits.length === 0 && (
                <p className="text-sm text-gray-400">Sem cursos configurados nesta instância.</p>
              )}
              <div className="flex flex-wrap gap-3">
                {dailyLimits.map((dl, i) => (
                  <label key={dl.programme} className="text-sm text-gray-700">
                    {dl.programme}
                    <input
                      type="number"
                      min={1}
                      step={0.5}
                      placeholder="—"
                      value={dl.max_minutes != null ? String(dl.max_minutes / 60) : ""}
                      onChange={(e) => {
                        const h = Number(e.target.value.replace(",", "."));
                        const max_minutes = e.target.value && h > 0 ? Math.round(h * 60) : null;
                        setDailyLimits(
                          dailyLimits.map((x, j) => (j === i ? { ...x, max_minutes } : x)),
                        );
                      }}
                      className={`${inputClass} ml-2 w-20`}
                    />
                  </label>
                ))}
              </div>
            </div>

            {cfgError && <p className="mt-4 text-sm text-red-600">{cfgError}</p>}

            <div className="mt-6 flex items-center gap-3">
              <Button onClick={saveConfig} disabled={cfgBusy}>
                Guardar configuração
              </Button>
              {cfgSaved && <span className="text-sm text-green-600">Guardado ✓</span>}
            </div>
          </>
        )}

        {pid === null && cfgError && <p className="mt-4 text-sm text-red-600">{cfgError}</p>}
      </Card>
    </div>
  );
}
