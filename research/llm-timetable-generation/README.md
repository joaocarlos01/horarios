# LLM Timetable Generation — arquivo (trabalho futuro / doutoramento)

Este diretório contém o **estudo de geração de horários por LLM** que foi **retirado da tese de
mestrado** e fica reservado para um futuro **doutoramento**. **Não faz parte da aplicação** — os
ficheiros foram movidos para aqui a partir de `src/horarios/` para manter a app e os testes limpos.

## O que é

Uma exploração de "a IA gerar o próprio horário", com três abordagens comparadas contra o motor
Greedy + Simulated Annealing:

- **Engine A — geração direta** (`optimizers/llm_direct_generator.py`): o LLM devolve as
  colocações diretamente em JSON. Só funciona em instâncias pequenas.
- **Engine B — LLM→OR-Tools** (`optimizers/llm_codegen_generator.py` + `optimizers/code_sandbox.py`):
  o LLM **escreve** um solver CP-SAT (OR-Tools) que corre isolado num contentor Docker
  (`docker/solver/Dockerfile`).
- **Comparação** (`use_cases/engine_comparison.py`): viabilidade, colocação, penalização soft e
  tempo, para comparar os motores.

Suporte: `optimizers/llm_instance_codec.py` (serialização Problem↔JSON), `llm/ollama_client.py`
(cliente Ollama), `optimizers/hybrid.py` e `optimizers/generator_factory.py` (fábrica de motores).
Testes em `tests/`.

## Principais conclusões

- O **pipeline funciona**: um solver OR-Tools correto corre no sandbox e produz um horário viável.
- **Modelos locais ≤14B** (gemma 8B, qwen2.5-coder 7B/14B) **não** conseguem escrever um solver sem
  bugs, mesmo com contrato claro e auto-reparação — consistente com a literatura (OptiMUS/NL4Opt
  usam modelos *frontier*).
- **Gotcha crítico do Ollama:** o `num_ctx` por omissão (2048) trunca o código gerado; é preciso
  ~16384.

## Para ressuscitar (no doutoramento)

Os módulos importavam de `horarios.*` (domínio e ports). Repor os caminhos de import (ou recolocar
sob `src/horarios/`) para voltar a correr. Precisa de Ollama (idealmente um modelo *coder*) e de
Docker para o Engine B.
