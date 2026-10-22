# Experiências da tese (capítulo Results)

Scripts que produzem os números e figuras do capítulo de resultados. Cada um grava os seus
ficheiros em `benchmarks/esgts/`. Nenhum número do capítulo é escrito à mão — vem destes CSVs.

## Instalação

```
pip install -e ".[experiments]"   # scipy, ortools, matplotlib (além do pacote base)
```

Os scripts que correm o motor sobre a instância ESGTS leem a base de dados via `DATABASE_URL`
(ficheiro `.env` na raiz do repo), tal como a aplicação.

## Scripts

| Script | Produz | Secção |
| --- | --- | --- |
| `run_esgts_parallel.py [workers]` | `runs.csv` — Greedy + Greedy+SA, 30 seeds × {1k,5k,10k,20k,50k}, uma linha por corrida (H1–H9, S1–S5) | §5.3 motor |
| `stats_esgts.py` | Friedman + Wilcoxon/Holm + A12 + mediana[IQR] a partir do `runs.csv` | §5.3 estatística |
| `cpsat_bound.py [segundos]` | `cpsat_bound.csv` — limite exato de colocação (CP-SAT, OR-Tools) | §5.3 limite |
| `convergence.py` | `convergence.csv` + `convergence.pdf/.png` — curva anytime (10 seeds) | §5.3 convergência |
| `sensitivity.py` | `sensitivity.csv` — grelha T0 × arrefecimento | §5.3 sensibilidade |
| `manual_timetable.py` | `manual_timetable.csv` — conflitos físicos do horário real (H1/H2/H3) | §5.3 manual |
| `capacity.py` | `capacity.csv` + `occupancy_heatmap.pdf/.png` — procura vs capacidade | §5.2.4 |
| `xai_validation.py` | `xai_validation.csv` — ground-truth, latência, contrafactual da camada XAI | §5.4 |
| `chat_benchmark.py` | `chat_benchmark.json` (congelado) + `chat_results.csv` — intenção/entidade do assistente | §5.5 |

## Ficheiro institucional (dados pessoais — NÃO versionado)

`manual_timetable.py` e `capacity.py` leem o ficheiro institucional em CSV (horário real da ESGTS),
que contém dados pessoais de docentes e **não é distribuído** no repositório. Indica o caminho com
a variável de ambiente `ESGTS_CSV`; por omissão procura em `~/Downloads/`:

```
set ESGTS_CSV=C:\caminho\para\H_2025-26_...(HorariosPExcel).csv   # Windows
python experiments\manual_timetable.py
```

## Figuras

As figuras (`convergence.pdf`, `occupancy_heatmap.pdf`) são geradas em `benchmarks/esgts/`.
Copiar para a pasta de figuras da tese antes de compilar o LaTeX.
