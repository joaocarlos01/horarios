"""Matriz de confusão de intenções do benchmark conversacional (RQ4).

Lê benchmarks/esgts/chat_results.csv (uma linha por pergunta, com expected_intent
e pred_intent) e grava benchmarks/esgts/intent_confusion.pdf (+.png), com rótulos
em inglês coerentes com o capítulo de Resultados.
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "benchmarks" / "esgts" / "chat_results.csv"

# intents internos -> rótulos em inglês (coerentes com a Tabela 4.16 e o texto)
LABELS = {
    "diagnostico": "Global status",
    "porque_falta": "Why not placed",
    "justificar": "Why this slot",
    "ajuda": "Help",
    "desconhecido": "Unknown",
}
ORDER = ["diagnostico", "porque_falta", "justificar", "ajuda", "desconhecido"]

idx = {k: i for i, k in enumerate(ORDER)}
n = len(ORDER)
mat = [[0] * n for _ in range(n)]

with open(CSV, encoding="utf-8") as f:
    for row in csv.DictReader(f):
        e = row["expected_intent"].strip()
        p = row["pred_intent"].strip()
        if e in idx and p in idx:
            mat[idx[e]][idx[p]] += 1

labels = [LABELS[k] for k in ORDER]
fig, ax = plt.subplots(figsize=(6.2, 5.2))
im = ax.imshow(mat, cmap="Blues", vmin=0)
ax.set_xticks(range(n)); ax.set_xticklabels(labels, rotation=40, ha="right", fontsize=9)
ax.set_yticks(range(n)); ax.set_yticklabels(labels, fontsize=9)
ax.set_xlabel("Predicted intent", fontsize=10)
ax.set_ylabel("Expected intent", fontsize=10)
vmax = max(max(r) for r in mat)
for i in range(n):
    for j in range(n):
        v = mat[i][j]
        if v:
            ax.text(j, i, str(v), ha="center", va="center",
                    color="white" if v > vmax / 2 else "black", fontsize=10)
fig.tight_layout()
fig.savefig(ROOT / "benchmarks" / "esgts" / "intent_confusion.pdf")
fig.savefig(ROOT / "benchmarks" / "esgts" / "intent_confusion.png", dpi=140)
print("Matriz (linhas=expected, colunas=pred):")
print("      " + "  ".join(f"{l[:8]:>8}" for l in labels))
for i, k in enumerate(ORDER):
    print(f"{LABELS[k][:12]:>12} " + "  ".join(f"{mat[i][j]:8d}" for j in range(n)))
print("diagonal =", sum(mat[i][i] for i in range(n)), "de 66")
print("figura: benchmarks/esgts/intent_confusion.pdf (+.png)")
