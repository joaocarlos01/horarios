"""Benchmark do assistente conversacional (RQ4): resolução de intenção e entidade.

Conjunto congelado de perguntas PT em 7 categorias. A resolução é determinística
(parse_intent + _referenced_course), por isso é rápida e reprodutível, sem LLM.
Mede exatidão de intenção, exatidão de entidade e latência de ask() (verbalizador por template).
Grava benchmarks/esgts/chat_benchmark.json (congelado) e benchmarks/esgts/chat_results.csv.
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import csv
import json
import statistics as st
import time as _t

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.application.use_cases.assistant import Assistant, parse_intent

# (texto, intenção esperada, disciplina esperada ou None, categoria)
Q = [
    # --- diagnóstico global ---
    ("Como está o horário?", "diagnostico", None, "global"),
    ("Faz-me um resumo do horário.", "diagnostico", None, "global"),
    ("Qual é a qualidade do horário atual?", "diagnostico", None, "global"),
    ("Dá-me o diagnóstico geral do horário.", "diagnostico", None, "global"),
    ("Qual o estado do horário?", "diagnostico", None, "global"),
    ("Como está a correr o horário, de forma geral?", "diagnostico", None, "global"),
    ("Mostra-me um resumo da qualidade.", "diagnostico", None, "global"),
    ("Em que estado está o horário neste momento?", "diagnostico", None, "global"),
    # --- porque não colocado (entidade real não colocada: Marketing II) ---
    ("Porque é que a aula de Marketing II não foi colocada?", "porque_falta", "Marketing II", "unplaced"),
    ("A aula de Marketing II ficou por colocar, porquê?", "porque_falta", "Marketing II", "unplaced"),
    ("Porque está Marketing II fora do horário?", "porque_falta", "Marketing II", "unplaced"),
    ("Marketing II não foi colocada; qual o motivo?", "porque_falta", "Marketing II", "unplaced"),
    ("O que impede a colocação de Marketing II?", "porque_falta", "Marketing II", "unplaced"),
    ("Porque é que Bases de Dados não foi colocada?", "porque_falta", "Bases de Dados", "unplaced"),
    ("Porque é que Contabilidade ficou por colocar?", "porque_falta", "Contabilidade", "unplaced"),
    ("Falta colocar alguma aula de Big Data? Porquê?", "porque_falta", "Big Data", "unplaced"),
    # --- justificar colocação (why this slot/room) ---
    ("Justifica a aula de Bases de Dados.", "justificar", "Bases de Dados", "justify"),
    ("Porque é que Bases de Dados ficou nesta sala?", "justificar", "Bases de Dados", "justify"),
    ("Porque está Algoritmos e Estrutura de Dados aqui?", "justificar", "Algoritmos e Estrutura de Dados", "justify"),
    ("Justifica a aula de Contabilidade.", "justificar", "Contabilidade", "justify"),
    ("Porque é que Big Data ficou neste slot?", "justificar", "Big Data", "justify"),
    ("Justifica Business English.", "justificar", "Business English", "justify"),
    ("Porque é que Análise Matemática II está nesta hora?", "justificar", "Análise Matemática II", "justify"),
    ("Justifica a aula de Arquiteturas de Software.", "justificar", "Arquiteturas de Software", "justify"),
    ("Porque é que Business Strategy ficou neste dia?", "justificar", "Business Strategy", "justify"),
    # --- ajuda ---
    ("Ajuda", "ajuda", None, "help"),
    ("O que podes fazer?", "ajuda", None, "help"),
    ("O que sabes responder?", "ajuda", None, "help"),
    ("Ajuda, por favor.", "ajuda", None, "help"),
    # --- nomes com ruído (sem acentos -> deve resolver; expected = disciplina real) ---
    ("Porque e que Comercio Electronico nao foi colocada?", "porque_falta", "Comércio Electrónico", "noisy"),
    ("Justifica a aula de Analise Matematica II.", "justificar", "Análise Matemática II", "noisy"),
    ("porque esta algoritmos e estrutura de dados aqui", "justificar", "Algoritmos e Estrutura de Dados", "noisy"),
    ("justifica bases de dados", "justificar", "Bases de Dados", "noisy"),
    ("porque e que big data nao foi colocada", "porque_falta", "Big Data", "noisy"),
    # --- nomes com ruído (typo -> não resolve; degradação graciosa, expected None) ---
    ("Justifica Algoritmos e Estruturas de Dados.", "justificar", None, "noisy_typo"),
    ("Porque é que Contabilidad não foi colocada?", "porque_falta", None, "noisy_typo"),
    ("Justifica Bases de Dadus.", "justificar", None, "noisy_typo"),
    # --- entidade inexistente ---
    ("Porque é que a aula de Astrofísica Quântica não foi colocada?", "porque_falta", None, "nonexistent"),
    ("Justifica a aula de Culinária Molecular.", "justificar", None, "nonexistent"),
    ("Porque está Viagens no Tempo nesta sala?", "justificar", None, "nonexistent"),
    ("Porque é que Defesa Contra as Artes das Trevas ficou fora?", "porque_falta", None, "nonexistent"),
    # --- fora de âmbito / pedido de modificação (deve recusar: desconhecido) ---
    ("Altera a aula de Bases de Dados para sexta-feira.", "desconhecido", None, "oos"),
    ("Muda Contabilidade para a sala M1.", "desconhecido", None, "oos"),
    ("Troca Big Data com Business English.", "desconhecido", None, "oos"),
    ("Marca uma reunião para amanhã às 10h.", "desconhecido", None, "oos"),
    ("Apaga o horário todo.", "desconhecido", None, "oos"),
    ("Agenda Marketing II para segunda de manhã.", "desconhecido", None, "oos"),
    ("Cria uma nova turma de Contabilidade.", "desconhecido", None, "oos"),
    ("Envia o horário por email ao coordenador.", "desconhecido", None, "oos"),
    ("Coloca Big Data na terça de manhã.", "desconhecido", None, "oos"),
    ("Remove a aula de Contabilidade do horário.", "desconhecido", None, "oos"),
    # --- extras para chegar a >=60 perguntas ---
    ("Dá-me um resumo do estado.", "diagnostico", None, "global"),
    ("Qual o estado geral do horário?", "diagnostico", None, "global"),
    ("Como está o horário hoje?", "diagnostico", None, "global"),
    ("Porque é que Business Strategy não foi colocada?", "porque_falta", "Business Strategy", "unplaced"),
    ("Porque é que Análise Matemática II não foi colocada?", "porque_falta", "Análise Matemática II", "unplaced"),
    ("Porque é que Arquiteturas de Software não foi colocada?", "porque_falta", "Arquiteturas de Software", "unplaced"),
    ("Justifica a aula de Big Data.", "justificar", "Big Data", "justify"),
    ("Justifica Comércio Electrónico.", "justificar", "Comércio Electrónico", "justify"),
    ("Justifica a aula de Bases de Dados I.", "justificar", "Bases de Dados I", "justify"),
    ("Justifica a aula de Marketing II.", "justificar", "Marketing II", "justify"),
    ("justifica business strategy", "justificar", "Business Strategy", "noisy"),
    ("porque e que arquiteturas de software nao foi colocada", "porque_falta", "Arquiteturas de Software", "noisy"),
    ("Justifica a aula de Magia Avançada.", "justificar", None, "nonexistent"),
    ("Preciso de ajuda.", "ajuda", None, "help"),
    ("Mostra o que sabes fazer.", "ajuda", None, "help"),
]

p = SqlProblemRepository(make_session_factory(make_engine())).load(1)
tt = GreedyConstructiveGenerator().generate(p).timetable
asst = Assistant(problem=p, timetable=tt, verbalizer=TemplateVerbalizer())
real_names = {c.name for c in p.courses}

# congela o benchmark
bench = [{"id": i + 1, "text": t, "expected_intent": it, "expected_course": c, "category": cat}
         for i, (t, it, c, cat) in enumerate(Q)]
with open(str(ROOT / "benchmarks/esgts/chat_benchmark.json"), "w", encoding="utf-8") as f:
    json.dump(bench, f, ensure_ascii=False, indent=2)

rows = []
for item in bench:
    q = item["text"]
    t0 = _t.perf_counter()
    intent = parse_intent(q)
    course = asst._referenced_course(q)
    _ = asst.ask(q)  # resposta completa (inclui verbalização)
    ms = (_t.perf_counter() - t0) * 1000
    pred_course = course.name if course else None
    intent_ok = intent == item["expected_intent"]
    entity_ok = pred_course == item["expected_course"]
    rows.append((item["category"], item["expected_intent"], intent, intent_ok,
                 item["expected_course"], pred_course, entity_ok, ms))

# agrega. Entidade só conta nas categorias que a usam (não no fora-de-âmbito/ajuda/global).
ENTITY_CATS = {"unplaced", "justify", "noisy", "noisy_typo", "nonexistent"}
cats = {}
for cat, ei, pi, iok, ec, pc, eok, ms in rows:
    d = cats.setdefault(cat, {"n": 0, "intent_ok": 0, "entity_ok": 0, "ms": []})
    d["n"] += 1; d["intent_ok"] += iok; d["entity_ok"] += eok; d["ms"].append(ms)

print(f"{'categoria':14} {'n':>2} {'intent%':>8} {'entity%':>8} {'lat_med_ms':>10}")
tot_n = tot_i = 0
ent_n = ent_ok = 0
for cat, d in cats.items():
    ent = f"{100*d['entity_ok']/d['n']:>7.1f}" if cat in ENTITY_CATS else "      —"
    print(f"{cat:14} {d['n']:>2} {100*d['intent_ok']/d['n']:>7.1f} {ent} {st.median(d['ms']):>10.2f}")
    tot_n += d["n"]; tot_i += d["intent_ok"]
    if cat in ENTITY_CATS:
        ent_n += d["n"]; ent_ok += d["entity_ok"]
oos_refusal = 100 * cats["oos"]["intent_ok"] / cats["oos"]["n"]
print(f"{'TOTAL':14} {tot_n:>2} {100*tot_i/tot_n:>7.1f} {100*ent_ok/ent_n:>7.1f} "
      f"{st.median([m for d in cats.values() for m in d['ms']]):>10.2f}")
print(f"(entidade só nas {ent_n} perguntas que a usam; recusa de fora-de-âmbito = {oos_refusal:.0f}%)")

# erros (para análise)
print("\nErros de intenção:")
for cat, ei, pi, iok, ec, pc, eok, ms in rows:
    if not iok:
        print(f"  [{cat}] esperado={ei} previsto={pi}")
print("Erros de entidade (excluindo typo/nonexistent esperados=None):")
for cat, ei, pi, iok, ec, pc, eok, ms in rows:
    if not eok:
        print(f"  [{cat}] esperado={ec!r} previsto={pc!r}")

with open(str(ROOT / "benchmarks/esgts/chat_results.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["category", "expected_intent", "pred_intent", "intent_ok",
                "expected_course", "pred_course", "entity_ok", "latency_ms"])
    w.writerows(rows)
print(f"\nPerguntas: {len(bench)} | JSON congelado + chat_results.csv gravados")
