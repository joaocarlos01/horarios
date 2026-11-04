"""Fidelidade do verbalizador LLM (RQ4): compara a saída do modelo local com o payload estruturado.

Para uma amostra de explicações (diagnóstico, não-colocado, e várias colocações), verifica
que cada facto numérico/hora da resposta do LLM aparece no payload estruturado dado ao
verbalizador. Grava benchmarks/esgts/llm_faithfulness.csv.

NOTA: o modelo local não corre com semente fixa, por isso os números podem variar entre
execuções; corre-se como amostra indicativa (ver texto do capítulo).
"""
from __future__ import annotations

import csv
import re
import statistics as st
import sys
import time as _t
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from horarios.adapters.outbound.llm.ollama_verbalizer import OllamaVerbalizer
from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.domain.services.explanation import diagnose, explain_assignment, explain_unplaced

MODEL = "gemma4:latest"
p = SqlProblemRepository(make_session_factory(make_engine())).load(1)
tt = GreedyConstructiveGenerator().generate(p).timetable
placed = {a.event_id for a in tt.assignments}

tmpl = TemplateVerbalizer()
llm = OllamaVerbalizer(model=MODEL)

# Amostra: diagnóstico + não-colocado + 8 colocações variadas.
# Referência = TODO o payload estruturado dado ao verbalizador (não só a frase do template).
cases = []
diag = diagnose(p, tt)
cases.append(("diagnosis", tmpl.diagnosis(diag), lambda: llm.diagnosis(diag)))
up = explain_unplaced(p, tt, "GE-MI3#2")
cases.append(("unplaced", tmpl.unplaced(up) + " " + up.detail + " " + up.suggestion,
              lambda: llm.unplaced(up)))
names = ["Algoritmos e Estrutura de Dados", "Bases de Dados", "Big Data", "Business English",
         "Contabilidade", "Análise Matemática II", "Comércio Electrónico", "Arquiteturas de Software"]
for nm in names:
    c = next((c for c in p.courses if c.name == nm), None)
    if not c:
        continue
    eid = next((e.id for e in p.events if e.course_id == c.id and e.id in placed), None)
    if eid:
        ex = explain_assignment(p, tt, eid)
        ref = tmpl.assignment(ex) + " " + " ".join(ex.satisfies) + " " + " ".join(ex.trade_offs)
        cases.append((f"assign:{nm[:16]}", ref, lambda ex=ex: llm.assignment(ex)))

NUM = re.compile(r"\d{1,2}:\d{2}|\d+")
faithful = 0
lat = []
print(f"{'caso':22} {'fiel':>5} {'nº factos':>9}  {'não suportados':>14}")
for name, ref_text, call in cases:
    t0 = _t.perf_counter()
    ans = call()
    lat.append((_t.perf_counter() - t0) * 1000)
    ref = ref_text.lower()
    bad = [tok for tok in NUM.findall(ans) if tok not in ref]
    ok = not bad
    faithful += ok
    print(f"{name:22} {('sim' if ok else 'NAO'):>5} {len(NUM.findall(ans)):>9}  {str(bad)[:14]:>14}")

print(f"\nFiéis (factos numéricos/horas todos no payload): {faithful}/{len(cases)}")
print(f"Latência LLM (mediana): {st.median(lat):.0f} ms  (modelo {MODEL})")
dest = ROOT / "benchmarks" / "esgts" / "llm_faithfulness.csv"
with open(dest, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["model", "cases", "faithful", "median_latency_ms"])
    w.writerow([MODEL, len(cases), faithful, round(st.median(lat))])
print(f"gravado {dest}")
