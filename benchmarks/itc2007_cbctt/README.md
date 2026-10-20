# Instances CB-CTT (ITC-2007 Track 3)

21 instances `comp01.ctt` … `comp21.ctt` au format `.ctt` (Udine).

**Source :** https://github.com/Docheinstein/itc2007-cct (datasets/), miroir des instances
officielles ITC-2007 Track 3 (curriculum-based course timetabling).

## best_known.csv

`best_known` = meilleure valeur connue du coût **UD2** (objectif mou) ; `lower_bound` = borne inférieure publiée.

**Source :** *Educational Timetabling: Problems, Benchmarks, and State-of-the-Art Results*,
arXiv:2201.07525, **Table 13** (colonnes UB / LB ; valeurs marquées `*` = optimum prouvé).
Les UB y agrègent les meilleurs résultats sous le budget-temps ITC-2007 (300–500 s).

Utilisé par `scripts/cbctt_gate.py` (porte de correction D9) pour calculer le gap au best-known.
