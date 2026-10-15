"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, type ProposedAction } from "@/lib/api";
import { Button } from "@/components/ui";

type Message =
  | { id: number; role: "user" | "assistant"; text: string }
  | {
      id: number;
      role: "action";
      action: ProposedAction;
      status: "pending" | "applied" | "discarded";
      note?: string;
    };

type DistributiveOmit<T, K extends keyof T> = T extends unknown ? Omit<T, K> : never;

const SUGGESTIONS = [
  "Como está o horário?",
  "Move a aula de Análise de Dados para quarta às 10h.",
  "E se o laboratório ficar indisponível à sexta-feira?",
];

export default function AssistentePage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const idRef = useRef(0);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  function push(msg: DistributiveOmit<Message, "id">) {
    idRef.current += 1;
    setMessages((m) => [...m, { ...msg, id: idRef.current } as Message]);
  }

  function updateAction(
    id: number,
    patch: { status?: "pending" | "applied" | "discarded"; note?: string },
  ) {
    setMessages((m) =>
      m.map((x) => (x.id === id && x.role === "action" ? { ...x, ...patch } : x)),
    );
  }

  async function send(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    setInput("");
    push({ role: "user", text: question });
    setBusy(true);
    try {
      const reply = await api.agentChat(question);
      push({ role: "assistant", text: reply.answer });
      for (const action of reply.proposed_actions) {
        push({ role: "action", action, status: "pending" });
      }
    } catch (err) {
      const text =
        err instanceof ApiError && err.status === 409
          ? "Ainda não há horário gerado. Vai a Horários, seleciona uma instância e gera/otimiza."
          : "Não foi possível obter resposta do servidor.";
      push({ role: "assistant", text });
    } finally {
      setBusy(false);
    }
  }

  async function confirm(id: number, action: ProposedAction) {
    setBusy(true);
    try {
      const result = await api.agentAct(action.tool, action.args);
      const conflicts = Array.isArray(result?.conflicts)
        ? (result.conflicts as unknown[]).length
        : null;
      const note =
        conflicts === null
          ? "Aplicado ✓"
          : conflicts === 0
            ? "Aplicado ✓ — sem conflitos"
            : `Aplicado ✓ — ${conflicts} conflito(s) introduzido(s)`;
      updateAction(id, { status: "applied", note });
    } catch (err) {
      updateAction(id, {
        note: err instanceof ApiError ? `Falhou: ${err.message}` : "Falhou ao aplicar.",
      });
    } finally {
      setBusy(false);
    }
  }

  function discard(id: number) {
    updateAction(id, { status: "discarded", note: "Ação descartada." });
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-gray-900">Assistente</h1>
        <p className="mt-1 text-sm text-gray-500">
          Pergunta sobre o horário ou pede alterações. A IA propõe as ações; tu confirmas antes de
          aplicar. Vê o resultado em Horários.
        </p>
      </div>

      <div className="flex h-[62vh] flex-col rounded-xl border border-gray-200 bg-white">
        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {messages.length === 0 && (
            <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
              <p className="text-sm text-gray-500">Experimenta:</p>
              <div className="flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    onClick={() => send(s)}
                    className="rounded-full border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-100"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) => {
            if (m.role === "action") {
              return (
                <div key={m.id} className="flex justify-start">
                  <div className="max-w-[85%] rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm">
                    <p className="font-medium text-gray-900">Ação proposta</p>
                    <p className="mt-1 text-gray-700">{m.action.description}</p>
                    {m.status === "pending" ? (
                      <>
                        <div className="mt-2 flex gap-2">
                          <Button onClick={() => confirm(m.id, m.action)} disabled={busy}>
                            Confirmar
                          </Button>
                          <Button variant="secondary" onClick={() => discard(m.id)} disabled={busy}>
                            Descartar
                          </Button>
                        </div>
                        {m.note && <p className="mt-2 text-xs text-red-600">{m.note}</p>}
                      </>
                    ) : (
                      <p
                        className={`mt-2 text-xs ${
                          m.status === "applied" ? "text-green-700" : "text-gray-500"
                        }`}
                      >
                        {m.note}
                      </p>
                    )}
                  </div>
                </div>
              );
            }
            return (
              <div key={m.id} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
                <div
                  className={`max-w-[80%] rounded-2xl px-4 py-2 text-sm ${
                    m.role === "user" ? "bg-gray-900 text-white" : "bg-gray-100 text-gray-800"
                  }`}
                >
                  {m.text}
                </div>
              </div>
            );
          })}

          {busy && (
            <div className="flex justify-start">
              <div className="rounded-2xl bg-gray-100 px-4 py-2 text-sm text-gray-400">A pensar…</div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
          className="flex gap-2 border-t border-gray-200 p-3"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Escreve a tua pergunta ou pedido…"
            className="flex-1 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-900 focus:outline-none"
          />
          <Button type="submit" disabled={busy}>
            Enviar
          </Button>
        </form>
      </div>
    </div>
  );
}
