# Requisitos

Documento vivo. Deriva da framework de 3 camadas do paper CAPSI2026 e das decisões
arquiteturais tomadas. Cada requisito tem um identificador estável para ser referenciado
em ADRs, testes e commits.

> **Estado:** rascunho da Iteração 0. O catálogo de restrições (secção 4) será fechado
> assim que o ficheiro de input real da escola (ESGTS) estiver disponível.

## 1. Âmbito

Sistema de apoio à decisão para construção de horários académicos (UCTP, *curriculum-based*),
articulando três camadas:

1. **Motor de otimização** — gera horários viáveis e de qualidade.
2. **Camada de explicabilidade** — justifica decisões e deteta/explica conflitos.
3. **Interface conversacional** — medeia em linguagem natural (NÃO otimiza).

## 2. Requisitos Funcionais (RF)

### Motor de otimização
- **RF-1** — Importar uma instância (cursos, docentes, salas, turmas, slots, restrições) a
  partir de um ficheiro institucional.
- **RF-2** — Configurar restrições paramétricamente (ativar/desativar, classificar como
  *hard* ou *soft*, atribuir peso às *soft*).
- **RF-3** — Gerar um horário inicial viável por método construtivo (greedy).
- **RF-4** — Melhorar o horário com meta-heurística (fase de melhoria), reduzindo a
  penalização das restrições *soft* sem violar as *hard*.
- **RF-5** — Reportar, para qualquer horário, o número de violações *hard* e a penalização
  *soft* total e desagregada por restrição.
- **RF-6** — Permitir re-otimização incremental após uma alteração pontual.

### Explicabilidade
- **RF-7** — Justificar uma atribuição concreta (porque é que o evento *E* ficou no slot *S*,
  sala *R*).
- **RF-8** — Detetar e listar conflitos (restrições ativas violadas) num horário.
- **RF-9** — Responder a perguntas contrafactuais ("porque não posso ter sexta à tarde
  livre?") identificando as restrições-bottleneck e a relaxação mínima que tornaria o
  pedido viável.

### Interface conversacional
- **RF-10** — Traduzir explicações e estado do motor para linguagem natural.
- **RF-11** — Interpretar pedidos do utilizador em linguagem natural e mapeá-los para
  consultas/ações sobre as camadas de otimização e explicabilidade.
- **RF-12** — O LLM nunca gera nem altera atribuições diretamente; apenas invoca operações
  expostas pelas camadas inferiores.

### Eventos e notificações
- **RF-13** — Publicar eventos de domínio em momentos relevantes (horário gerado, conflito
  detetado, otimização concluída) num *event bus* in-process.
- **RF-14** — Permitir que *handlers* subscrevam eventos para produzir notificações.

## 3. Requisitos Não-Funcionais (RNF)

- **RNF-1 — Arquitetura hexagonal.** O domínio não depende de tecnologia. As setas de import
  apontam sempre para dentro (`domain` ← `application` ← `adapters`).
- **RNF-2 — Substituibilidade.** Motor, persistência, LLM e interface são adapters trocáveis
  atrás de *ports*, sem alterar o domínio.
- **RNF-3 — Reprodutibilidade.** Execuções com a mesma seed produzem o mesmo resultado (RNG
  controlado).
- **RNF-4 — Tipagem estática.** `mypy --strict` limpo no domínio.
- **RNF-5 — Cobertura de testes.** Domínio com testes unitários; alvo de cobertura a ativar
  na Iteração 0.4.
- **RNF-6 — Viabilidade primeiro.** Um horário só é entregável com zero violações *hard*.
- **RNF-7 — Multilingue PT.** Mensagens ao utilizador em português.
- **RNF-8 — Persistência inicial em-memória.** Repositórios in-memory atrás de ports;
  MySQL/SQLite entram numa iteração posterior sem alterar o domínio.

## 4. Catálogo de restrições (provisório)

> A fechar com o ficheiro de input da escola. A formulação geral do UCTP (Schaerf 1999;
> Burke & Petrovic 2002) dá o ponto de partida abaixo.

### Hard (violação ⇒ horário inviável)
- **H1** — Um docente não pode ter dois eventos no mesmo slot.
- **H2** — Uma turma não pode ter dois eventos no mesmo slot.
- **H3** — Uma sala não pode ter dois eventos no mesmo slot.
- **H4** — A capacidade da sala ≥ número de alunos do evento.
- **H5** — Um evento não pode ser colocado num slot de indisponibilidade do seu docente.

### Soft (violação ⇒ penalização ponderada)
- **S1** — Respeitar preferências de horário dos docentes.
- **S2** — Minimizar janelas (*idle gaps*) nos horários das turmas/docentes.
- **S3** — Distribuir a carga de forma equilibrada ao longo da semana.
- **S4** — Adequação pedagógica da sala (features requeridas pelo evento).

## 5. Rastreabilidade

Cada iteração do README mapeia para os RF acima: Iter 1 → RF-1, RF-3; Iter 2 → RF-4, RF-6;
Iter 3 → RF-7..RF-9; Iter 4 → RF-10..RF-12; Iter 5 → interface web + RF-13, RF-14.
