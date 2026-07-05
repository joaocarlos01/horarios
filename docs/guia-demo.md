# Guião de Demonstração — Sistema de Horários

Guião passo-a-passo para mostrar e testar o trabalho feito (Iterações 0–3). Cada passo tem:
**o comando**, **o que faz**, **o que dizer** e a **saída esperada**.

> Tempo total da demo: ~5 minutos. Tudo corre localmente, sobre dados reais da ESGTS.

---

## Antes de começar (1 min)

Abre um terminal (PowerShell) na pasta do projeto e ativa o ambiente:

```powershell
cd C:\horarios
.venv\Scripts\Activate.ps1
```

A partir daqui, o comando `horarios` fica disponível. Confirma:

```powershell
horarios --help
```

Deves ver os subcomandos: `extrair-template`, `importar`, `gerar`, `otimizar`, `explicar`.

> **Se `horarios` não for reconhecido:** usa `.venv\Scripts\horarios.exe` em vez de `horarios`
> em todos os comandos abaixo.

---

## Os três conceitos-chave (o que dizer se perguntarem)

### 🧱 Greedy (algoritmo construtivo "guloso")
Constrói o horário **do zero, uma aula de cada vez**, colocando cada evento na **primeira
posição válida** (dia, hora, sala) que não viola nenhuma regra rígida — e **nunca volta atrás**.

- **Analogia:** sentar convidados num casamento um a um, cada um na primeira cadeira livre que
  serve, sem reorganizar os já sentados.
- **Vantagem:** é rápido e dá logo uma solução **viável** de partida.
- **Limite:** é "míope" — uma boa escolha inicial pode bloquear escolhas seguintes, por isso não
  chega ao óptimo e pode deixar algumas aulas por colocar.
- **No sistema:** é a **fase construtiva** do motor; respeita as restrições *hard* e produz o
  horário inicial que o passo seguinte vai melhorar.

### 🔥 Simulated Annealing (arrefecimento simulado)
Uma **meta-heurística** inspirada na metalurgia (*annealing* = arrefecer metal devagar para os
átomos assentarem numa estrutura mais estável). **Parte de uma solução e vai fazendo pequenas
alterações aleatórias**: aceita sempre as que melhoram e, **com probabilidade decrescente,
também aceita algumas que pioram**.

- **Porquê aceitar pioras?** Para **escapar a ótimos locais** — soluções boas mas não as
  melhores, onde qualquer mudança isolada piora. Piorar temporariamente permite sair do beco.
- **A "temperatura":** no início está "quente" (aceita mais pioras, explora muito); vai
  "arrefecendo" (fica mais exigente) até estabilizar numa boa solução.
- **Analogia:** abanar uma caixa de bolas para as assentar no fundo — abana-se com força no
  início e cada vez mais devagar, até assentarem no ponto mais baixo.
- **No sistema:** é a **fase de melhoria**; parte do greedy, realoca eventos, **baixa a
  penalização soft e coloca mais aulas**, sem nunca quebrar as restrições *hard*. É determinista
  (mesma seed → mesmo resultado).

### 💡 XAI (Explainable AI — Inteligência Artificial Explicável)
Conjunto de técnicas que tornam as decisões de um sistema automático **compreensíveis e
justificáveis** para as pessoas, em vez de uma "caixa preta".

- **Porque importa aqui:** as instituições resistem a horários automáticos que não entendem. O
  paper defende que um bom sistema **não basta produzir um bom horário — tem de o explicar e
  justificar**.
- **No sistema:** diagnostica o horário, reparte a penalização por causa (preferências, janelas,
  distribuição, salas) e — o mais importante — **explica porque cada aula não foi colocada e qual
  a alteração mínima que a resolveria** (raciocínio *contrafactual*: "porque é que não posso ter
  sexta à tarde livre?").

---

## Que ficheiros ter abertos (e onde está cada parte)

**No Excel**, tem aberto:
- `C:\horarios\data\samples\horarios_input_template.xlsx` — o input gerado (Passo 1).

**No VS Code**, tem estas abas abertas (uma por peça que vais mostrar):

| Para mostrar... | Abre este ficheiro | Onde exatamente |
|---|---|---|
| Todos os comandos (a "porta de entrada") | `src/horarios/adapters/inbound/cli/main.py` | `gerar` (linha 99), `otimizar` (124), `explicar` (159) |
| **gerar** — fase construtiva (greedy) | `src/horarios/adapters/outbound/optimizers/greedy.py` | classe `GreedyConstructiveGenerator` (linha 28), método `generate` |
| **otimizar** — Simulated Annealing | `src/horarios/adapters/outbound/optimizers/simulated_annealing.py` | classe `SimulatedAnnealingOptimizer` (linha 32), método `optimize` (~61) |
| A função objetivo e as restrições soft | `src/horarios/domain/constraints/soft.py` + `src/horarios/domain/services/evaluation.py` | S1–S4 (linhas 35, 63, 90, 116); `soft_penalty` |
| **explicar** — explicabilidade (XAI) | `src/horarios/domain/services/explanation.py` | `diagnose` (168), `explain_unplaced` (102), `soft_breakdown` (70) |
| As restrições hard (H1–H5) | `src/horarios/domain/constraints/hard.py` | uma classe por restrição |
| O modelo de domínio (a "linguagem" do problema) | `src/horarios/domain/model/` | `problem.py`, `courses.py`, `time.py` |

> **Dica de arquitetura:** repara que a *lógica* (greedy, SA, explicação) está em `domain/` e
> `adapters/outbound/`, e os comandos em `adapters/inbound/cli/`. O comando só orquestra — a
> inteligência está no domínio. É a arquitetura hexagonal na prática: amanhã trocas a CLI por uma
> interface web sem mexer numa linha da lógica.

**Sugestão de ordem das abas** (esquerda→direita, segue a demo): `main.py` → `greedy.py` →
`simulated_annealing.py` → `soft.py` → `explanation.py`.

---

## Passo 0 (opcional, impressiona) — Qualidade de código

```powershell
pytest -q
mypy src/horarios
```

**O que dizer:** "O projeto tem 52 testes automatizados, verificação estática de tipos estrita
(mypy --strict) e linting — engenharia de nível profissional, não um protótipo descartável."

**Saída esperada:** `52 passed` e `Success: no issues found`.

---

## Passo 1 — Da folha de Excel real ao input normalizado

```powershell
horarios extrair-template "C:\Users\João Carlos\Downloads\H_2025-26_S22026_4_11-ComMestrados.xlsx" --simular-indisp
```

**O que faz:** lê o horário **real** da escola (folha `HorariosPExcel`, 741 linhas) e **deriva
automaticamente** um ficheiro de input normalizado (`data/samples/horarios_input_template.xlsx`),
com uma folha por entidade: Salas, Docentes, Turmas, Disciplinas, etc.

**O que dizer:** "O sistema pega no horário real da escola — com dados 'sujos' (salas escritas
de várias formas, horas mal formatadas, linhas vazias) — normaliza tudo, deteta 25 salas, 108
docentes, 232 disciplinas, e reporta as linhas que não conseguiu importar. As capacidades das
salas e ~1/3 das aulas de mestrado online são simuladas, porque não constam do ficheiro."

**Saída esperada:**
```
Template escrito em: data\samples\horarios_input_template.xlsx
  Salas: 25 | Docentes: 108 | Turmas: 85 | Disciplinas: 232
  Sessões: 672 válidas de 741 (69 ignoradas — ver folha 'Relatorio').
```

---

## Passo 2 — Inspeção visual do input (abre o Excel)

Abre `C:\horarios\data\samples\horarios_input_template.xlsx` no Excel.

**O que mostrar:** percorre as folhas **Salas**, **Docentes**, **Turmas**, **Disciplinas**,
**Indisponibilidades**, **Preferencias** e **Relatorio**.

**O que dizer:** "Este é o input que o professor/coordenador poderá no futuro editar diretamente
(ou fazer no software). Repara na folha **Relatorio**: documenta as 69 linhas que não foram
importadas e porquê — transparência total sobre o tratamento dos dados."

---

## Passo 3 — Importar e validar a instância

```powershell
horarios importar data\samples\horarios_input_template.xlsx
```

**O que faz:** lê o template normalizado e constrói a instância do problema (`Problem`),
**validando a integridade referencial** (uma disciplina não pode apontar para um docente ou
turma que não existe).

**O que dizer:** "Aqui expandimos as disciplinas nas sessões concretas a agendar — 672 eventos —
e validamos que os dados são coerentes. Se houvesse uma referência inválida, o sistema recusava
com uma mensagem clara."

**Saída esperada:**
```
Instância importada de: data\samples\horarios_input_template.xlsx
  Salas: 25 | Docentes: 108 | Turmas: 85 | Disciplinas: 232 | Eventos a agendar: 672
  Indisponibilidades declaradas: 42
```

---

## Passo 4 — CAMADA 1: gerar e otimizar o horário

```powershell
horarios otimizar data\samples\horarios_input_template.xlsx --iteracoes 8000
```

**O que faz:** o **motor de otimização híbrido** da framework:
1. **Fase construtiva (greedy):** coloca os eventos respeitando as restrições *hard*.
2. **Fase de melhoria (Simulated Annealing):** reempacota e coloca mais eventos, reduzindo a
   penalização das restrições *soft*, sem nunca violar as *hard*.

**O que dizer:** "Esta é a primeira camada da framework. O greedy dá uma solução viável inicial;
o Simulated Annealing melhora-a. Repara que a meta-heurística faz as duas coisas ao mesmo tempo:
**coloca mais eventos** e **reduz a penalização soft**, mantendo sempre **zero violações hard** —
ou seja, o horário é sempre utilizável."

**Saída esperada** (números variam com `--iteracoes`; são deterministas para a mesma seed):
```
  Greedy:      578/672 colocados | penalização soft 663.8
  SA (8000 it): ~635/672 colocados | penalização soft ~500
  Violações hard: 0 (0 = horário viável).
```

> Para o melhor resultado, corre com `--iteracoes 20000` (demora ~15 s): ~639/672, soft ~452.

---

## Passo 5 — CAMADA 2: explicabilidade (XAI)

```powershell
horarios explicar data\samples\horarios_input_template.xlsx --iteracoes 8000
```

**O que faz:** produz um **diagnóstico explicável** do horário: viabilidade, penalização soft
**desagregada por restrição**, e — o mais importante — **explica porque é que cada evento não foi
colocado**, identificando a restrição-bottleneck e sugerindo a **relaxação mínima**.

**O que dizer:** "Esta é a segunda camada — a explicabilidade. O sistema não só produz um bom
horário: **justifica-o**. Vê o detalhe: a penalização soft está repartida por tipo (preferências
de docentes, janelas, distribuição, salas). E para cada aula que ficou por colocar, o sistema diz
**exatamente porquê** — 'o docente já está ocupado em todos os slots livres da turma' — e **o que
seria preciso relaxar** para a colocar. Isto é o raciocínio contrafactual do paper: responde a
perguntas do tipo 'porque é que não consigo isto?'."

**Saída esperada:**
```
=== Diagnóstico do horário ===
Viabilidade: 0 violações hard (VIÁVEL).   Colocados: ~635/672.

Penalização soft total: ~500
  [S1] Preferências de docentes: ...    [S2] Janelas nos horários: ...
  [S3] Distribuição da carga: ...        [S4] Adequação das salas: ...

Eventos não colocados: ~37 — porquê:
  36x docente_ocupado
  1x sem_sala
Exemplos (com relaxação sugerida):
  - Comércio eletrónico (25 alunos): docente já ocupado em todos os slots livres da turma.
    -> Relaxação mínima: aliviar a carga/indisponibilidade do docente Carla Murteira.
```

---

## Passo 6 (opcional) — CAMADA 2: justificar uma colocação

```powershell
horarios justificar data\samples\horarios_input_template.xlsx
```

**O que faz:** para 3 aulas de exemplo (ou uma específica com `--evento INF-AED#1`), explica
**porque ficou naquele slot/sala**: as regras rígidas que satisfaz (H1–H5) e os compromissos
soft que implica.

**O que dizer:** "A explicabilidade também funciona no sentido inverso: não só diz o que falta,
como **justifica cada decisão tomada** — que regras respeita e que compromissos assume (ex.:
'o docente está fora da sua preferência de horário'). É a transparência total que o paper defende."

---

## Passo 7 (opcional) — CAMADA 3: perguntar ao assistente

```powershell
horarios perguntar data\samples\horarios_input_template.xlsx "Como está o horário?"
horarios perguntar data\samples\horarios_input_template.xlsx "Porque é que a aula de <disciplina> não foi colocada?"
```

Ou entra em **modo diálogo** (conversa contínua, escreve `sair` para terminar):

```powershell
horarios perguntar data\samples\horarios_input_template.xlsx
```

**O que faz:** a terceira camada — um assistente que **responde em linguagem natural** a
perguntas sobre o horário, apoiando-se na camada de explicabilidade.

**O que dizer:** "Esta é a terceira e última camada da framework: a interface conversacional. O
utilizador pergunta em português e o sistema responde — 'o horário está viável, coloquei 633 de
672 aulas, ficaram algumas por causa da sobrecarga de docentes'. Por agora a resposta é gerada
por **templates determinísticos** (funciona offline, sem custos), mas a arquitetura permite
ligar um LLM (Ollama, Claude...) por cima, sem mudar nada no resto do sistema."

---

## Mapa para a framework do paper (o "grande quadro")

| Camada do paper | Estado | Onde na demo |
|---|---|---|
| **1. Motor de otimização** (metaheurística híbrida) | ✅ Feito | Passo 4 (`otimizar`) |
| **2. Explicabilidade** (XAI, contrafactuais) | 🚧 Em curso | Passo 5 (`explicar`) |
| **3. Interface conversacional** (assistente) | 🚧 Em curso | Passo 7 (`perguntar`) |

**Transversal:** arquitetura **hexagonal** (o domínio não depende de tecnologia — dá para trocar
Excel→BD, CLI→web, SA→algoritmo genético sem tocar na lógica de negócio), dados reais da ESGTS,
52 testes, mypy strict.

---

## Achados de investigação (bom para discutir com os professores)

1. **Salas de computadores sobre-lotadas:** a procura de aulas que precisam de computadores está
   a ~101% da capacidade das 7 salas disponíveis — o sistema **quantifica** um gargalo real.
2. **Coortes de mestrado mal estruturadas na fonte:** os códigos de mestrado fundiam várias
   coortes numa só "turma" impossível (585h/semana); o sistema **detetou** e a modelação foi
   corrigida (cada disciplina de mestrado como coorte própria).
3. **O sistema distingue o inviável do sub-ótimo:** os ~37 eventos por colocar são explicados —
   quase todos por sobrecarga genuína de docentes, não por falha do algoritmo.

---

## Próximos passos (o que vem a seguir)

- **Iteração 3 (a terminar):** justificação por-atribuição ("porque é que ESTA aula ficou neste
  slot?") e contrafactuais mais ricos.
- **Iteração 4:** interface conversacional (LLM) que **verbaliza** estas explicações em diálogo.
- **Iteração 5:** interface web (Next.js) como segundo adapter, sem alterar o domínio.
- **Comparação de meta-heurísticas:** acrescentar Algoritmo Genético como segundo optimizer.

---

## Resolução de problemas

- **`horarios` não reconhecido** → ativa o venv (`​.venv\Scripts\Activate.ps1`) ou usa
  `.venv\Scripts\horarios.exe`.
- **Acentos estranhos na consola** → já tratado (saída forçada a UTF-8); usa o Windows Terminal
  para melhor visualização.
- **Resultados ligeiramente diferentes** → são deterministas para a mesma seed e `--iteracoes`;
  mais iterações = melhor resultado (mais lento).
