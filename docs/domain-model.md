# Modelo de Domínio

O núcleo do sistema. Independente de tecnologia (BD, web, LLM). Modela o UCTP
*curriculum-based* como entidades, *value objects* e restrições.

> **Estado:** rascunho da Iteração 0. Os atributos concretos (sobretudo de restrições e
> features de salas) serão confirmados com o ficheiro de input da escola.

## 0. Origem dos dados

O instance inicial é **derivado do horário recorrente atual da ESGTS** (folha `HorariosPExcel`
do ficheiro `H_2025-26_S22026_*.xlsx`): cada linha é uma sessão já agendada, da qual se
extraem cursos, disciplinas, docentes, salas e turmas. Notas de mapeamento:

- `Dia` 2–7 → Segunda–Sábado (numeração portuguesa; o importador converte para `Day`).
- `Tur` (TA/TB/TC) = turno prático; integra a identidade da `StudentGroup`.
- **Capacidades de sala são simuladas** (não constam do ficheiro).
- Nomes de sala precisam de normalização (`SI2`/`Si2`, salas virtuais `Teams`, multi-sala).
- As folhas `Folha1`/`Folha2` são exceções pontuais (testes, trocas) e ficam fora do instance.

## 1. Conceitos

| Conceito | Tipo | Descrição |
|----------|------|-----------|
| **Day** | value object | Dia da semana (Seg–Sáb). |
| **TimeSlot** | value object | Intervalo (dia, início, fim). Conflito por *sobreposição* — os horários reais da ESGTS não usam grelha fixa. |
| **Room** (Sala) | entidade | Espaço com capacidade e *features* (ex.: laboratório, projetor). |
| **Instructor** (Docente) | entidade | Leciona eventos; tem slots de indisponibilidade e preferências. |
| **StudentGroup** (Turma) | entidade | Conjunto de alunos de um currículo; tem dimensão. |
| **Course** (UC) | entidade | Unidade curricular: docente, turma(s), nº de sessões/semana, features de sala requeridas. |
| **Event** (Sessão) | entidade | Unidade a agendar. Uma aula de um *Course*. Um curso com N sessões/semana gera N eventos. |
| **Assignment** | value object | Colocação de um *Event* num par (TimeSlot, Room). |
| **Timetable** (Horário) | agregado | Conjunto de *Assignments*. O *output* do motor. |
| **Problem** (Instância) | agregado | O *input*: todos os recursos, eventos, slots e restrições ativas. |
| **Constraint** | conceito | Regra *hard* ou *soft* que avalia um *Timetable* face a um *Problem*. |
| **Violation** | value object | Uma instância de incumprimento de uma restrição (com penalização). |

## 2. Diagrama de classes

```mermaid
classDiagram
    class Day {
        <<enumeration>>
        MONDAY..SATURDAY
    }
    class TimeSlot {
        <<value object>>
        +Day day
        +time start
        +time end
        +overlaps(other) bool
    }
    class Room {
        +str id
        +str name
        +int capacity
        +frozenset~str~ features
    }
    class Instructor {
        +str id
        +str name
        +frozenset~TimeSlot~ unavailability
    }
    class StudentGroup {
        +str id
        +str name
        +int size
    }
    class Course {
        +str id
        +str name
        +str instructor_id
        +tuple~str~ group_ids
        +int weekly_sessions
        +frozenset~str~ required_features
    }
    class Event {
        +str id
        +str course_id
    }
    class Assignment {
        <<value object>>
        +str event_id
        +TimeSlot slot
        +str room_id
    }
    class Timetable {
        +tuple~Assignment~ assignments
        +with_assignment(a) Timetable
    }
    class Problem {
        +rooms, instructors, groups
        +courses, events, slots
        +constraints
    }
    class Constraint {
        <<interface>>
        +bool is_hard
        +str id
        +evaluate(Timetable, Problem) list~Violation~
    }
    class Violation {
        <<value object>>
        +str constraint_id
        +float penalty
        +str message
    }

    Course --> Instructor
    Course --> StudentGroup
    Event --> Course
    Assignment --> TimeSlot
    Assignment --> Room
    Timetable o-- Assignment
    Problem o-- Event
    Problem o-- Constraint
    Constraint ..> Violation
```

## 3. Invariantes principais

- `Room.capacity > 0`, `StudentGroup.size > 0`, `Course.weekly_sessions >= 1`.
- `TimeSlot.period >= 0`; dois `TimeSlot` são iguais sse (dia, período) coincidem.
- Um `Timetable` viável tem, no máximo, um `Assignment` por `event_id`.
- *Value objects* são imutáveis (frozen); entidades têm identidade (`id`).

## 4. A camada de restrições

`Constraint` é o ponto de extensão central. Cada restrição:
- declara `is_hard` (inviabiliza) ou não (penaliza);
- avalia um `Timetable` no contexto de um `Problem` e devolve zero ou mais `Violation`.

Isto permite (a) configurar o catálogo parametricamente (RF-2), (b) somar penalizações *soft*
para a função objetivo do motor, e (c) alimentar a explicabilidade — uma `Violation` carrega
a mensagem e a restrição que a originou, base para o raciocínio contrafactual (RF-9).

O catálogo concreto (H1–H5, S1–S4) está em [`requirements.md`](requirements.md#4-catálogo-de-restrições-provisório).

## 5. Fronteiras (o que NÃO pertence ao domínio)

- Leitura de Excel/CSV → adapter outbound `importers`.
- Algoritmo greedy / meta-heurística → adapter outbound `optimizers` (o domínio só define o
  *port* e a função objetivo via restrições).
- Persistência → adapter outbound (em-memória por agora).
- LLM e formatação conversacional → adapter outbound `llm`.
- *Event bus* → infraestrutura de aplicação; o domínio apenas **emite** eventos de domínio.
