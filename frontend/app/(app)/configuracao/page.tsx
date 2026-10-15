"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  type Course,
  type Group,
  type InstanceSummary,
  type Instructor,
  type Problem,
  type Room,
} from "@/lib/api";
import { EntityCrud, type EntityConfig, type FormValues } from "@/components/entity-crud";
import { BlockManager } from "@/components/block-manager";
import { ProgrammeManager } from "@/components/programme-manager";
import { Badge, Button, Card } from "@/components/ui";

type Tab = "cursos" | "salas" | "docentes" | "turmas" | "disciplinas" | "blocos";
const TABS: { key: Tab; label: string }[] = [
  { key: "cursos", label: "Cursos" },
  { key: "salas", label: "Salas" },
  { key: "docentes", label: "Docentes" },
  { key: "turmas", label: "Turmas" },
  { key: "disciplinas", label: "Disciplinas" },
  { key: "blocos", label: "Blocos" },
];

// Conversores de valores do formulário (string/boolean) para os DTOs.
const str = (v: string | boolean) => String(v).trim();
const strOrNull = (v: string | boolean) => str(v) || null;
const num = (v: string | boolean, fallback = 0) => (str(v) === "" ? fallback : Number(v));
const numOrNull = (v: string | boolean) => (str(v) === "" ? null : Number(v));
const list = (v: string | boolean) =>
  str(v)
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
const fmtHours = (m: number) => (m % 60 === 0 ? `${m / 60}h` : `${Math.floor(m / 60)}h${m % 60}`);

export default function ConfiguracaoPage() {
  const [problems, setProblems] = useState<Problem[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [summary, setSummary] = useState<InstanceSummary | null>(null);
  const [tab, setTab] = useState<Tab>("salas");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Dados para a aba "Blocos" (os blocos são configurados por disciplina).
  const [courses, setCourses] = useState<Course[]>([]);
  const [instructors, setInstructors] = useState<Instructor[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);
  const [selectedProgramme, setSelectedProgramme] = useState<string>("");
  const [courseFilter, setCourseFilter] = useState<string>("");

  const refreshProblems = useCallback(async () => {
    setProblems(await api.listProblems());
  }, []);

  useEffect(() => {
    refreshProblems().catch(() => setError("Não foi possível ligar ao servidor."));
  }, [refreshProblems]);

  useEffect(() => {
    if ((tab !== "blocos" && tab !== "disciplinas") || activeId === null) return;
    Promise.all([api.courses(activeId), api.instructors(activeId), api.groups(activeId)])
      .then(([cs, is, gs]) => {
        setCourses(cs);
        setInstructors(is);
        setGroups(gs);
        const progs = [...new Set(cs.map((c) => c.programme).filter(Boolean))] as string[];
        const prog = progs[0] ?? "";
        const inProg = cs.filter((c) => !prog || c.programme === prog);
        setSelectedProgramme(prog);
        setSelectedCourseId(inProg[0]?.id ?? null);
      })
      .catch(() => setError("Não foi possível carregar os dados dos blocos."));
  }, [tab, activeId]);

  async function selectProblem(id: number) {
    setBusy(true);
    setError(null);
    try {
      setSummary(await api.selectProblem(id));
      setActiveId(id);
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
      setError(err instanceof ApiError ? err.message : "Falha ao importar.");
    } finally {
      setBusy(false);
    }
  }

  async function deleteActive() {
    if (activeId === null || !window.confirm("Apagar toda esta instância?")) return;
    await api.deleteProblem(activeId);
    setActiveId(null);
    setSummary(null);
    await refreshProblems();
  }

  const pid = activeId;
  const selectedCourse = courses.find((c) => c.id === selectedCourseId) ?? null;
  const programmes = [...new Set(courses.map((c) => c.programme).filter(Boolean))].sort((a, b) =>
    String(a).localeCompare(String(b), "pt"),
  ) as string[];
  const coursesInProgramme = selectedProgramme
    ? courses.filter((c) => c.programme === selectedProgramme)
    : courses;

  const roomsConfig: EntityConfig<Room> | null = pid === null ? null : {
    title: "Sala",
    fields: [
      { key: "code", label: "Código", type: "text" },
      { key: "name", label: "Nome", type: "text" },
      { key: "capacity", label: "Capacidade", type: "number" },
      { key: "features", label: "Features (separadas por vírgula)", type: "list" },
      { key: "is_virtual", label: "Sala virtual (online)", type: "boolean" },
    ],
    columns: [
      { key: "code", label: "Código" },
      { key: "name", label: "Nome" },
      { key: "capacity", label: "Cap." },
      { key: "features", label: "Features", render: (r) => r.features.join(", ") },
      { key: "is_virtual", label: "Virtual", render: (r) => (r.is_virtual ? "Sim" : "Não") },
    ],
    load: () => api.rooms(pid),
    save: (v: FormValues, id) => {
      const data = {
        code: str(v.code),
        name: str(v.name),
        capacity: num(v.capacity, 30),
        features: list(v.features),
        is_virtual: Boolean(v.is_virtual),
      };
      return (id ? api.updateRoom(id, data) : api.createRoom(pid, data)).then(() => {});
    },
    remove: (id) => api.deleteRoom(id),
    toValues: (r) => ({
      code: r.code,
      name: r.name,
      capacity: String(r.capacity),
      features: r.features.join(", "),
      is_virtual: r.is_virtual,
    }),
  };

  const instructorsConfig: EntityConfig<Instructor> | null = pid === null ? null : {
    title: "Docente",
    fields: [
      { key: "code", label: "Código", type: "text" },
      { key: "name", label: "Nome", type: "text" },
      { key: "active", label: "Ativo", type: "boolean", default: true },
      {
        key: "category",
        label: "Vínculo",
        type: "select",
        options: [
          { value: "", label: "—" },
          { value: "quadro", label: "Quadro" },
          { value: "contratado", label: "Contratado" },
        ],
      },
    ],
    columns: [
      { key: "code", label: "Código" },
      { key: "name", label: "Nome" },
      {
        key: "category",
        label: "Vínculo",
        render: (i) =>
          i.category === "quadro" ? "Quadro" : i.category === "contratado" ? "Contratado" : "—",
      },
      { key: "active", label: "Estado", render: (i) => (i.active ? "Ativo" : "Inativo") },
    ],
    load: () => api.instructors(pid),
    save: (v: FormValues, id) => {
      const data = {
        code: str(v.code),
        name: str(v.name),
        active: Boolean(v.active),
        category: strOrNull(v.category),
      };
      return (id ? api.updateInstructor(id, data) : api.createInstructor(pid, data)).then(() => {});
    },
    remove: (id) => api.deleteInstructor(id),
    toValues: (i) => ({ code: i.code, name: i.name, active: i.active, category: i.category ?? "" }),
  };

  const groupsConfig: EntityConfig<Group> | null = pid === null ? null : {
    title: "Turma",
    fields: [
      { key: "code", label: "Código", type: "text" },
      { key: "name", label: "Nome", type: "text" },
      { key: "size", label: "Dimensão", type: "number" },
      { key: "programme", label: "Curso", type: "text" },
      { key: "year", label: "Ano", type: "number" },
      { key: "turno", label: "Turno", type: "text" },
    ],
    columns: [
      { key: "code", label: "Código" },
      { key: "name", label: "Nome" },
      { key: "size", label: "Dim." },
      { key: "programme", label: "Curso" },
      { key: "year", label: "Ano" },
    ],
    load: () => api.groups(pid),
    save: (v: FormValues, id) => {
      const data = {
        code: str(v.code),
        name: str(v.name),
        size: num(v.size, 30),
        programme: strOrNull(v.programme),
        year: numOrNull(v.year),
        turno: strOrNull(v.turno),
      };
      return (id ? api.updateGroup(id, data) : api.createGroup(pid, data)).then(() => {});
    },
    remove: (id) => api.deleteGroup(id),
    toValues: (g) => ({
      code: g.code,
      name: g.name,
      size: String(g.size),
      programme: g.programme ?? "",
      year: g.year !== null ? String(g.year) : "",
      turno: g.turno ?? "",
    }),
  };

  const coursesConfig: EntityConfig<Course> | null = pid === null ? null : {
    title: "Disciplina",
    fields: [
      { key: "code", label: "Código", type: "text" },
      { key: "name", label: "Nome", type: "text" },
      { key: "total_hours", label: "Carga total do período (h)", type: "number" },
      { key: "enrollment", label: "Inscritos (vazio = usar turmas)", type: "number" },
      { key: "online", label: "Online", type: "boolean" },
      { key: "programme", label: "Curso", type: "text" },
      { key: "year", label: "Ano", type: "number" },
      { key: "instructor_code", label: "Código do docente (vazio = a contratar)", type: "text" },
      { key: "group_codes", label: "Códigos das turmas (por vírgula)", type: "list" },
      { key: "required_features", label: "Features requeridas (por vírgula)", type: "list" },
    ],
    columns: [
      { key: "code", label: "Código" },
      { key: "name", label: "Nome" },
      { key: "instructor_code", label: "Docente", render: (c) => c.instructor_code || "A contratar" },
      { key: "group_codes", label: "Turmas", render: (c) => c.group_codes.join(", ") },
      { key: "total_minutes", label: "Carga total", render: (c) => fmtHours(c.total_minutes) },
      { key: "weekly_minutes", label: "Carga/sem", render: (c) => fmtHours(c.weekly_minutes) },
      { key: "enrollment", label: "Inscritos", render: (c) => (c.enrollment !== null ? String(c.enrollment) : "—") },
      { key: "online", label: "Online", render: (c) => (c.online ? "Sim" : "Não") },
    ],
    load: () =>
      api
        .courses(pid)
        .then((cs) =>
          courseFilter ? cs.filter((c) => (c.programme ?? "") === courseFilter) : cs,
        ),
    save: (v: FormValues, id) => {
      const data = {
        code: str(v.code),
        name: str(v.name),
        weekly_minutes: 60, // o backend recalcula a partir de total_minutes ÷ semanas letivas
        total_minutes: Math.round(num(v.total_hours, 1) * 60),
        enrollment: numOrNull(v.enrollment),
        online: Boolean(v.online),
        per_turno: false,
        programme: strOrNull(v.programme),
        year: numOrNull(v.year),
        instructor_code: strOrNull(v.instructor_code),
        group_codes: list(v.group_codes),
        required_features: list(v.required_features),
      };
      return (id ? api.updateCourse(id, data) : api.createCourse(pid, data)).then(() => {});
    },
    remove: (id) => api.deleteCourse(id),
    toValues: (c) => ({
      code: c.code,
      name: c.name,
      total_hours: String(c.total_minutes / 60),
      enrollment: c.enrollment !== null ? String(c.enrollment) : "",
      online: c.online,
      programme: c.programme ?? "",
      year: c.year !== null ? String(c.year) : "",
      instructor_code: c.instructor_code ?? "",
      group_codes: c.group_codes.join(", "),
      required_features: c.required_features.join(", "),
    }),
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-gray-900">Configuração de problemas</h1>
        <p className="mt-1 text-sm text-gray-500">
          Importa uma instância e edita salas, docentes, turmas e disciplinas.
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
            Importar do Excel (ESGTS)
          </Button>
          {activeId !== null && (
            <Button variant="secondary" onClick={deleteActive} disabled={busy}>
              Apagar instância
            </Button>
          )}
        </div>

        {summary && (
          <div className="mt-4 flex flex-wrap gap-2">
            <Badge>{summary.rooms} salas</Badge>
            <Badge>{summary.instructors} docentes</Badge>
            <Badge>{summary.groups} turmas</Badge>
            <Badge>{summary.courses} disciplinas</Badge>
          </div>
        )}
      </Card>

      {error && <p className="text-sm text-red-600">{error}</p>}

      {pid && (
        <div>
          <div className="mb-4 flex flex-wrap gap-1">
            {TABS.map((t) => (
              <button
                key={t.key}
                onClick={() => setTab(t.key)}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                  tab === t.key ? "bg-gray-900 text-white" : "text-gray-600 hover:bg-gray-100"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {tab === "cursos" && <ProgrammeManager key={`cursos-${pid}`} problemId={pid} />}
          {tab === "salas" && roomsConfig && (
            <EntityCrud key={`salas-${pid}`} config={roomsConfig} />
          )}
          {tab === "docentes" && instructorsConfig && (
            <EntityCrud key={`docentes-${pid}`} config={instructorsConfig} />
          )}
          {tab === "turmas" && groupsConfig && (
            <EntityCrud key={`turmas-${pid}`} config={groupsConfig} />
          )}
          {tab === "disciplinas" && coursesConfig && (
            <div className="space-y-4">
              <div>
                <label htmlFor="curso-disc" className="block text-sm font-medium text-gray-700">
                  Filtrar por curso
                </label>
                <select
                  id="curso-disc"
                  value={courseFilter}
                  onChange={(e) => setCourseFilter(e.target.value)}
                  className="mt-1 min-w-56 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
                >
                  <option value="">Todos os cursos</option>
                  {programmes.map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
              </div>
              <EntityCrud key={`disciplinas-${pid}-${courseFilter}`} config={coursesConfig} />
            </div>
          )}
          {tab === "blocos" && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-4">
                <div>
                  <label htmlFor="curso-blocos" className="block text-sm font-medium text-gray-700">
                    Curso
                  </label>
                  <select
                    id="curso-blocos"
                    value={selectedProgramme}
                    onChange={(e) => {
                      const prog = e.target.value;
                      setSelectedProgramme(prog);
                      const inProg = courses.filter((c) => c.programme === prog);
                      setSelectedCourseId(inProg[0]?.id ?? null);
                    }}
                    className="mt-1 min-w-56 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
                  >
                    {programmes.length === 0 && <option value="">Sem cursos</option>}
                    {programmes.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label
                    htmlFor="disciplina-blocos"
                    className="block text-sm font-medium text-gray-700"
                  >
                    Disciplina
                  </label>
                  <select
                    id="disciplina-blocos"
                    value={selectedCourseId ?? ""}
                    onChange={(e) => setSelectedCourseId(Number(e.target.value))}
                    className="mt-1 min-w-56 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
                  >
                    <option value="" disabled>
                      {coursesInProgramme.length ? "Selecionar…" : "Sem disciplinas"}
                    </option>
                    {coursesInProgramme.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.code} — {c.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {selectedCourse && (
                <BlockManager
                  key={selectedCourse.id}
                  course={selectedCourse}
                  instructors={instructors}
                  groups={groups}
                />
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
