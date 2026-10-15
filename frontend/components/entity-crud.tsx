"use client";

// CRUD genérico (tabela + formulário em modal) configurável por entidade.

import { useCallback, useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { Button } from "./ui";

export interface Field {
  key: string;
  label: string;
  type: "text" | "number" | "boolean" | "list" | "select";
  options?: { value: string; label: string }[]; // só para type "select"
  default?: string | boolean; // valor inicial ao criar um registo novo
}

export type FormValues = Record<string, string | boolean>;

export interface Column<T> {
  key: string;
  label: string;
  render?: (item: T) => string;
}

export interface EntityConfig<T extends { id: number }> {
  title: string;
  fields: Field[];
  columns: Column<T>[];
  load: () => Promise<T[]>;
  save: (values: FormValues, id: number | null) => Promise<void>;
  remove: (id: number) => Promise<void>;
  toValues: (item: T) => FormValues;
}

function emptyValues(fields: Field[]): FormValues {
  const values: FormValues = {};
  for (const f of fields) {
    values[f.key] = f.default ?? (f.type === "boolean" ? false : "");
  }
  return values;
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

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: Field;
  value: string | boolean;
  onChange: (value: string | boolean) => void;
}) {
  if (field.type === "boolean") {
    return (
      <label className="flex items-center gap-2 text-sm text-gray-700">
        <input
          type="checkbox"
          checked={Boolean(value)}
          onChange={(e) => onChange(e.target.checked)}
        />
        {field.label}
      </label>
    );
  }
  if (field.type === "select") {
    return (
      <div>
        <label className="block text-sm font-medium text-gray-700">{field.label}</label>
        <select
          value={String(value)}
          onChange={(e) => onChange(e.target.value)}
          className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
        >
          {(field.options ?? []).map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>
    );
  }
  return (
    <div>
      <label className="block text-sm font-medium text-gray-700">{field.label}</label>
      <input
        type={field.type === "number" ? "number" : "text"}
        value={String(value)}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
      />
    </div>
  );
}

export function EntityCrud<T extends { id: number }>({ config }: { config: EntityConfig<T> }) {
  const [items, setItems] = useState<T[]>([]);
  const [editing, setEditing] = useState<{ id: number | null; values: FormValues } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(() => {
    setLoading(true);
    config
      .load()
      .then(setItems)
      .catch(() => setError("Falha ao carregar os registos."))
      .finally(() => setLoading(false));
  }, [config]);

  useEffect(() => {
    reload();
  }, [reload]);

  async function submit() {
    if (!editing) return;
    setError(null);
    try {
      await config.save(editing.values, editing.id);
      setEditing(null);
      reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao guardar.");
    }
  }

  async function del(item: T) {
    if (!window.confirm("Apagar este registo?")) return;
    try {
      await config.remove(item.id);
      reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao apagar.");
    }
  }

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <span className="text-sm text-gray-500">{items.length} registos</span>
        <Button onClick={() => setEditing({ id: null, values: emptyValues(config.fields) })}>
          Adicionar
        </Button>
      </div>

      {error && !editing && <p className="mb-3 text-sm text-red-600">{error}</p>}

      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="min-w-full text-sm">
          <thead className="border-b border-gray-200 bg-gray-50 text-left text-gray-600">
            <tr>
              {config.columns.map((c) => (
                <th key={c.key} className="px-4 py-2 font-medium">
                  {c.label}
                </th>
              ))}
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id} className="border-b border-gray-100 last:border-0">
                {config.columns.map((c) => (
                  <td key={c.key} className="px-4 py-2 text-gray-800">
                    {c.render
                      ? c.render(item)
                      : String((item as Record<string, unknown>)[c.key] ?? "")}
                  </td>
                ))}
                <td className="px-4 py-2 text-right whitespace-nowrap">
                  <button
                    onClick={() => setEditing({ id: item.id, values: config.toValues(item) })}
                    className="text-gray-600 hover:underline"
                  >
                    Editar
                  </button>
                  <button
                    onClick={() => del(item)}
                    className="ml-3 text-red-600 hover:underline"
                  >
                    Apagar
                  </button>
                </td>
              </tr>
            ))}
            {!loading && items.length === 0 && (
              <tr>
                <td
                  colSpan={config.columns.length + 1}
                  className="px-4 py-6 text-center text-gray-400"
                >
                  Sem registos.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {editing && (
        <Modal
          title={editing.id ? `Editar — ${config.title}` : `Novo — ${config.title}`}
          onClose={() => setEditing(null)}
        >
          <div className="space-y-3">
            {config.fields.map((f) => (
              <FieldInput
                key={f.key}
                field={f}
                value={editing.values[f.key]}
                onChange={(val) =>
                  setEditing({ ...editing, values: { ...editing.values, [f.key]: val } })
                }
              />
            ))}
            {error && <p className="text-sm text-red-600">{error}</p>}
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setEditing(null)}>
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
