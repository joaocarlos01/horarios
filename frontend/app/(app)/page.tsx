"use client";

import Link from "next/link";

const CARDS = [
  {
    href: "/configuracao",
    title: "Configuração",
    text: "Importa o ficheiro da escola e edita salas, docentes, turmas e disciplinas.",
  },
  {
    href: "/horarios",
    title: "Horários",
    text: "Gera e otimiza o horário e visualiza-o em grelha.",
  },
  {
    href: "/assistente",
    title: "Assistente",
    text: "Faz perguntas sobre o horário em linguagem natural.",
  },
];

export default function PainelPage() {
  return (
    <div>
      <h1 className="text-2xl font-semibold text-gray-900">Painel</h1>
      <p className="mt-1 text-sm text-gray-500">
        Bem-vindo ao sistema de horários. Começa por configurar uma instância.
      </p>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {CARDS.map((c) => (
          <Link
            key={c.href}
            href={c.href}
            className="rounded-xl border border-gray-200 bg-white p-5 transition-shadow hover:shadow-sm"
          >
            <h2 className="font-medium text-gray-900">{c.title}</h2>
            <p className="mt-1 text-sm text-gray-500">{c.text}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
