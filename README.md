# Horários — Sistema Inteligente para Geração e Otimização Assistida de Horários Académicos

Tese de Mestrado · ESGTS · IPSantarém
Autor: João Vinagre · Orientador: Filipe Madeira

## Visão geral

Sistema de apoio à decisão para construção de horários académicos, que articula três
camadas funcionais conforme o framework conceptual proposto na revisão de literatura:

1. **Motor de otimização** — abordagem híbrida (construtiva + meta-heurística)
2. **Camada de explicabilidade** — justificação e auditabilidade das decisões
3. **Interface conversacional** — mediação linguística através de LLM

O projeto adota arquitetura **hexagonal** (Ports & Adapters) para isolar o domínio
das preocupações tecnológicas e permitir substituição de motor, LLM, persistência
e interface sem alterar a lógica de negócio.

## Estado do desenvolvimento

| Iteração | Descrição | Estado |
|----------|-----------|--------|
| 0 | Setup, requisitos, modelo de domínio, esqueleto hexagonal | ✅ Concluída |
| 1 | Importador Excel (horário ESGTS → instance) + gerador construtivo greedy | ✅ Concluída |
| 2 | Meta-heurística de melhoria (Simulated Annealing) | ✅ Concluída |
| 3 | Camada de explicabilidade (diagnóstico + justificação + contrafactuais) | ✅ Concluída |
| 4 | Assistente conversacional (CLI, verbalizador determinístico; adapter LLM opcional) | 🚧 Em curso |
| 5 | Interface web: API HTTP (FastAPI) ✅ + frontend Next.js (por fazer) | 🚧 Em curso |
| 6 | Caso de estudo na ESGTS | ⏳ Por iniciar |

## Setup de desenvolvimento

Requer Python 3.11+.

```bash
# Criar e ativar ambiente virtual
python -m venv .venv
source .venv/bin/activate          # Linux/macOS
# .venv\Scripts\activate           # Windows

# Instalar o projeto em modo editável com ferramentas de desenvolvimento
pip install -e ".[dev]"

# Copiar template de configuração local
cp .env.example .env
```

## Comandos do quotidiano

```bash
# Correr todos os testes (com cobertura)
pytest

# Apenas testes do domínio (rápidos)
pytest tests/unit/domain

# Verificação de tipos
mypy src/horarios

# Linter + formatter
ruff check src tests
ruff format src tests

# Verificar tudo de uma vez (recomendado antes de commitar)
ruff check src tests && ruff format --check src tests && mypy src/horarios && pytest
```

## Estrutura do projeto

```
src/horarios/
├── domain/          ← núcleo: entidades, value objects, restrições, regras
├── application/     ← casos de uso e ports (interfaces)
└── adapters/        ← implementações concretas (CLI, Excel, BD, LLM, web)
```

A regra arquitetural fundamental: **as setas de import apontam sempre para dentro**.
- `domain/` não importa de `application/` nem de `adapters/`
- `application/` só importa de `domain/`
- `adapters/` importam de `application/` e `domain/`

Esta regra é validada por mypy e por inspeção manual; um teste arquitetural
automatizado será adicionado na Iteração 0.

## Documentação

- [`docs/requirements.md`](docs/requirements.md) — requisitos funcionais e não-funcionais
- [`docs/domain-model.md`](docs/domain-model.md) — modelo de domínio (UML/Mermaid)
- [`docs/adr/`](docs/adr/) — registos de decisões arquiteturais (ADRs)

## Licença

Proprietária. Trabalho académico desenvolvido no âmbito do mestrado.
