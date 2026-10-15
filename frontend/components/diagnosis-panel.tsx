// Painel de diagnóstico (XAI): viabilidade, penalização soft por restrição, não-colocados.

import type { Diagnosis } from "@/lib/api";
import { Badge } from "./ui";

export function DiagnosisPanel({ diagnosis }: { diagnosis: Diagnosis }) {
  const maxPenalty = Math.max(1, ...diagnosis.soft_breakdown.map((b) => b.penalty));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        {diagnosis.viable ? (
          <Badge tone="green">Viável — 0 violações rígidas</Badge>
        ) : (
          <Badge tone="red">Inviável — {diagnosis.hard_violations} violações</Badge>
        )}
        <span className="text-sm text-gray-600">
          {diagnosis.placed} de {diagnosis.total} aulas colocadas
        </span>
      </div>

      {diagnosis.hard_breakdown.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-red-700">
            Violações rígidas (impedem a viabilidade)
          </h3>
          <ul className="space-y-2">
            {diagnosis.hard_breakdown.map((h) => (
              <li
                key={h.constraint_id}
                className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm"
              >
                <p className="font-medium text-red-800">
                  [{h.constraint_id}] {h.description} — {h.count}
                </p>
                <ul className="mt-1 space-y-0.5 text-xs text-red-700">
                  {h.samples.map((s, i) => (
                    <li key={i}>• {s}</li>
                  ))}
                  {h.count > h.samples.length && (
                    <li className="text-red-400">… e mais {h.count - h.samples.length}.</li>
                  )}
                </ul>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <h3 className="mb-2 text-sm font-semibold text-gray-900">
          Penalização de qualidade (soft): {diagnosis.soft_total.toFixed(0)}
        </h3>
        <div className="space-y-2">
          {diagnosis.soft_breakdown.map((b) => (
            <div key={b.constraint_id}>
              <div className="flex justify-between text-xs text-gray-600">
                <span>
                  [{b.constraint_id}] {b.description}
                </span>
                <span>
                  {b.penalty.toFixed(0)} ({b.count})
                </span>
              </div>
              <div className="mt-1 h-2 w-full rounded-full bg-gray-100">
                <div
                  className="h-2 rounded-full bg-gray-800"
                  style={{ width: `${(b.penalty / maxPenalty) * 100}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      {diagnosis.unplaced.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-gray-900">
            Aulas não colocadas: {diagnosis.unplaced.length}
          </h3>
          <ul className="space-y-2">
            {diagnosis.unplaced.slice(0, 20).map((u, i) => (
              <li key={i} className="rounded-lg border border-gray-200 bg-white p-3 text-sm">
                <p className="text-gray-800">{u.detail}</p>
                <p className="mt-1 text-xs text-gray-500">→ {u.suggestion}</p>
              </li>
            ))}
          </ul>
          {diagnosis.unplaced.length > 20 && (
            <p className="mt-2 text-xs text-gray-400">
              … e mais {diagnosis.unplaced.length - 20}.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
