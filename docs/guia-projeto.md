# Guia do Projeto — Montagem, Execução e Algoritmos

Sistema inteligente de geração e otimização assistida de horários académicos (UCTP), a
implementação da framework de 3 camadas do paper CAPSI2026. Backend Python (hexagonal) +
frontend Next.js, sobre dados reais da ESGTS.

---

## 1. Pré-requisitos

| Ferramenta | Versão | Para quê |
|---|---|---|
| Python | 3.11+ | Backend (domínio, motor, API) |
| Node.js | 20+ (LTS) | Frontend (Next.js) |
| MySQL | 8+ | Persistência das instâncias e utilizadores |

---

## 2. Montar o projeto (do zero)

### 2.1. Backend

```powershell
cd C:\horarios

# Ambiente virtual + dependências
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

# Configuração local (copiar e preencher)
copy .env.example .env
#   DATABASE_URL=mysql+pymysql://root:PASSWORD@localhost/bd_horarios
#   JWT_SECRET=<um segredo qualquer>

# Criar a base de dados e as tabelas
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p < db\schema.sql

# Criar o utilizador administrador
horarios criar-admin --username admin --password admin
```

### 2.2. Frontend

```powershell
cd C:\horarios\frontend
npm install
```

---

## 3. Correr a versão web

**Dois terminais:**

```powershell
# Terminal 1 — Backend (API em http://127.0.0.1:8000, docs em /docs)
cd C:\horarios
.venv\Scripts\activate
horarios servir

# Terminal 2 — Frontend (http://localhost:3000)
cd C:\horarios\frontend
npm run dev
```

Abrir **http://localhost:3000** e entrar com **admin / admin**.

### Percurso de demonstração (~3 min)
1. **Login** → entra na aplicação.
2. **Configuração** → "Importar do Excel (ESGTS)" cria a instância na BD; percorre as tabelas
   (Salas, Docentes, Turmas, Disciplinas) e edita um registo (guarda em BD ao vivo).
3. **Horários** → seleciona a instância, carrega em **Otimizar**; vê a **grelha** do horário e o
   separador **Diagnóstico** (viabilidade, penalização por restrição, aulas não colocadas com
   explicação).

---

## 4. Algoritmos implementados

O motor é **híbrido** (construtivo + meta-heurística), como recomenda a literatura de UCTP.

### 4.1. Fase construtiva — *Greedy* (guloso)
`GreedyConstructiveGenerator`. Coloca os eventos um a um, do **mais restrito para o menos**
(ordenado por nº de alunos, duração e features requeridas), escolhendo a **primeira posição**
(dia, hora, sala) que **não viola nenhuma restrição rígida**. Determinístico e rápido, com
índices de ocupação para verificação incremental. Produz um horário viável inicial.

### 4.2. Fase de melhoria — *Simulated Annealing*
`SimulatedAnnealingOptimizer`. Parte do horário greedy e aplica **movimentos de vizinhança**
(realocar/colocar um evento noutro slot/sala viável). **Aceita sempre melhorias** e, com
**probabilidade decrescente com a temperatura** (`exp(-Δ/T)`, arrefecimento geométrico), também
aceita pioras — o que permite escapar a ótimos locais. Minimiza a **função objetivo** e coloca
eventos em falta, **sem nunca introduzir violações rígidas**. Determinístico (seed).

### 4.3. Restrições
- **Hard (H1–H5)** — inviabilizam o horário: sem sobreposição de docente (H1), de turma (H2) e
  de sala (H3); capacidade da sala (H4); indisponibilidade do docente (H5).
- **Soft (S1–S4)** — penalizam a qualidade: preferências de docentes (S1), janelas nos horários
  (S2), distribuição da carga semanal (S3), adequação pedagógica das salas (S4).
- **Função objetivo** = soma ponderada das penalizações *soft* (o que o SA minimiza).

### 4.4. Explicabilidade (XAI)
- **Diagnóstico** do horário (viabilidade + penalização desagregada por restrição).
- **Contrafactual** — porque é que uma aula não foi colocada, qual a restrição-*bottleneck* e a
  **relaxação mínima** que a resolveria; e "o que seria preciso para libertar esta janela?".
- **Justificação por atribuição** — porque é que uma aula ficou naquele slot/sala.

### 4.5. Assistente conversacional
Interpreta perguntas em linguagem natural (deteção de intenção + correspondência com nomes reais
de disciplinas) e **verbaliza** as explicações da camada XAI. Usa um verbalizador determinístico
(por templates); a arquitetura permite plugar um LLM (Ollama/Claude) por cima, sem alterar o resto.

---

## 5. Arquitetura e qualidade

- **Hexagonal (Ports & Adapters):** o domínio (UCTP, restrições, motor conceptual) não depende de
  tecnologia; a CLI, a API web, o Excel, a BD e o LLM são *adapters* trocáveis.
- **Backend:** Python, FastAPI (API + JWT), SQLAlchemy/MySQL (persistência).
- **Frontend:** Next.js (App Router) + Tailwind CSS, cliente tipado que consome a API.
- **Qualidade:** ~70 testes automatizados, `mypy --strict` e `ruff` limpos.

**As 3 camadas da framework do paper**, todas presentes: (1) motor de otimização, (2)
explicabilidade, (3) interface conversacional.

---

## 6. Comandos úteis (CLI)

```powershell
horarios extrair-template <ficheiro.xlsx>   # horário real da escola -> input normalizado
horarios importar <template.xlsx>           # valida a instância
horarios otimizar <template.xlsx>           # greedy + Simulated Annealing
horarios explicar <template.xlsx>           # diagnóstico + contrafactuais
horarios perguntar <template.xlsx> "..."    # assistente conversacional
horarios servir                             # arranca a API web
```
