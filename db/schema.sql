-- ============================================================================
-- Esquema da base de dados — Sistema de Horários (bd_horarios)
-- MySQL 8+ · InnoDB · utf8mb4
--
-- Executar:  mysql -u root < db/schema.sql
--
-- Mapeia o modelo de domínio (salas, docentes, turmas, disciplinas) + suporta
-- autenticação (users) e horários guardados (timetables/assignments).
-- Nota: 'alunos' são modelados como turmas (student_groups) com dimensão, tal
-- como no domínio e no ficheiro Excel da escola.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS bd_horarios
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE bd_horarios;

-- Ordem de drop respeita as chaves estrangeiras (filhos primeiro).
DROP TABLE IF EXISTS scenario_changes;
DROP TABLE IF EXISTS assignments;
DROP TABLE IF EXISTS timetables;
DROP TABLE IF EXISTS academic_breaks;
DROP TABLE IF EXISTS programme_years;
DROP TABLE IF EXISTS programmes;
DROP TABLE IF EXISTS block_groups;
DROP TABLE IF EXISTS block_turnos;
DROP TABLE IF EXISTS course_blocks;
DROP TABLE IF EXISTS course_groups;
DROP TABLE IF EXISTS courses;
DROP TABLE IF EXISTS student_groups;
DROP TABLE IF EXISTS instructor_slots;
DROP TABLE IF EXISTS instructors;
DROP TABLE IF EXISTS rooms;
DROP TABLE IF EXISTS programme_online_days;
DROP TABLE IF EXISTS shift_windows;
DROP TABLE IF EXISTS problems;
DROP TABLE IF EXISTS lecture_types;
DROP TABLE IF EXISTS users;

-- ----------------------------------------------------------------------------
-- Utilizadores (autenticação). O hash da password é gerado pela aplicação
-- (nunca guardar passwords em texto simples).
-- ----------------------------------------------------------------------------
CREATE TABLE users (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(60)  NOT NULL UNIQUE,
  email         VARCHAR(120) UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role          VARCHAR(20)  NOT NULL DEFAULT 'admin',
  created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Tipologia de horas (referência global): T, TP, P, PL.
-- ----------------------------------------------------------------------------
CREATE TABLE lecture_types (
  id   INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(10) NOT NULL UNIQUE,
  name VARCHAR(60) NOT NULL
) ENGINE=InnoDB;

INSERT INTO lecture_types (code, name) VALUES
  ('T',  'Teórica'),
  ('TP', 'Teórico-Prática'),
  ('P',  'Prática'),
  ('PL', 'Prática Laboratorial');

-- ----------------------------------------------------------------------------
-- Instância / problema. Cada import de Excel cria (ou atualiza) um problema;
-- todas as entidades abaixo pertencem a um problema.
-- ----------------------------------------------------------------------------
CREATE TABLE problems (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  name            VARCHAR(150) NOT NULL,
  description     VARCHAR(255),
  semester_start  DATE,                        -- início do semestre (calendário)
  ignore_holidays BOOLEAN   NOT NULL DEFAULT TRUE,  -- feriados contam como letivos ou não
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Salas. features separadas por ';' (ex.: 'computadores;projetor').
-- ----------------------------------------------------------------------------
CREATE TABLE rooms (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  problem_id INT          NOT NULL,
  code       VARCHAR(40)  NOT NULL,
  name       VARCHAR(120) NOT NULL,
  capacity   INT          NOT NULL,
  features   VARCHAR(255) NOT NULL DEFAULT '',
  is_virtual BOOLEAN      NOT NULL DEFAULT FALSE,
  UNIQUE (problem_id, code),
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Docentes.
-- ----------------------------------------------------------------------------
CREATE TABLE instructors (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  problem_id INT          NOT NULL,
  code       VARCHAR(40)  NOT NULL,
  name       VARCHAR(120) NOT NULL,
  active     BOOLEAN      NOT NULL DEFAULT TRUE,
  category   VARCHAR(20),  -- 'quadro' | 'contratado'; NULL = não especificado
  UNIQUE (problem_id, code),
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Indisponibilidades (restrição hard H5) e preferências (soft S1) dos docentes.
-- day_of_week: 1=Segunda ... 7=Domingo (ISO).
-- ----------------------------------------------------------------------------
CREATE TABLE instructor_slots (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  instructor_id INT NOT NULL,
  kind          ENUM('unavailable','preferred') NOT NULL,
  day_of_week   TINYINT NOT NULL,
  start_time    TIME    NOT NULL,
  end_time      TIME    NOT NULL,
  FOREIGN KEY (instructor_id) REFERENCES instructors(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Turmas (coortes). Identidade = curso + ano + turno.
-- ----------------------------------------------------------------------------
CREATE TABLE student_groups (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  problem_id INT          NOT NULL,
  code       VARCHAR(60)  NOT NULL,
  name       VARCHAR(120) NOT NULL,
  programme  VARCHAR(40),
  year       INT,
  turno      VARCHAR(10),
  size       INT          NOT NULL,
  UNIQUE (problem_id, code),
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Disciplinas. required_features separadas por ';'.
-- ----------------------------------------------------------------------------
CREATE TABLE courses (
  id                INT AUTO_INCREMENT PRIMARY KEY,
  problem_id        INT          NOT NULL,
  code              VARCHAR(60)  NOT NULL,
  name              VARCHAR(150) NOT NULL,
  programme         VARCHAR(40),
  year              INT,
  instructor_id     INT,
  weekly_minutes    INT          NOT NULL DEFAULT 60,
  enrollment        INT,  -- nº de inscritos; NULL = usar dimensões das turmas (legado)
  online            BOOLEAN      NOT NULL DEFAULT FALSE,
  per_turno         BOOLEAN      NOT NULL DEFAULT FALSE,
  required_features VARCHAR(255) NOT NULL DEFAULT '',
  UNIQUE (problem_id, code),
  FOREIGN KEY (problem_id)    REFERENCES problems(id)    ON DELETE CASCADE,
  FOREIGN KEY (instructor_id) REFERENCES instructors(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Relação N:N entre disciplinas e turmas (uma disciplina pode ser partilhada).
-- ----------------------------------------------------------------------------
CREATE TABLE course_groups (
  course_id INT NOT NULL,
  group_id  INT NOT NULL,
  PRIMARY KEY (course_id, group_id),
  FOREIGN KEY (course_id) REFERENCES courses(id)        ON DELETE CASCADE,
  FOREIGN KEY (group_id)  REFERENCES student_groups(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Blocos por tipologia (T/TP/P/PL) de uma disciplina. SEM blocos = disciplina homogénea
-- (default: Teórica presencial). session_minutes: durações ';'-separadas (ex.: '120;60').
-- A audiência (turmas) deriva-se ao carregar, a partir do tipo + turno.
-- ----------------------------------------------------------------------------
CREATE TABLE course_blocks (
  id                INT AUTO_INCREMENT PRIMARY KEY,
  course_id         INT          NOT NULL,
  kind              VARCHAR(10)  NOT NULL,
  instructor_id     INT,
  online            BOOLEAN      NOT NULL DEFAULT FALSE,
  session_minutes   VARCHAR(120) NOT NULL DEFAULT '',
  required_features VARCHAR(255) NOT NULL DEFAULT '',
  num_turnos        INT          NOT NULL DEFAULT 1,  -- 1 = comum; N = desdobrado em N turnos
  FOREIGN KEY (course_id)     REFERENCES courses(id)     ON DELETE CASCADE,
  FOREIGN KEY (instructor_id) REFERENCES instructors(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- Docente de cada turno de um bloco desdobrado (um registo por turno, 1-indexado).
CREATE TABLE block_turnos (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  block_id      INT NOT NULL,
  turno_index   INT NOT NULL,
  instructor_id INT,
  FOREIGN KEY (block_id)      REFERENCES course_blocks(id) ON DELETE CASCADE,
  FOREIGN KEY (instructor_id) REFERENCES instructors(id)   ON DELETE SET NULL
) ENGINE=InnoDB;

-- Audiência (turmas) de um bloco — N:N.
CREATE TABLE block_groups (
  block_id INT NOT NULL,
  group_id INT NOT NULL,
  PRIMARY KEY (block_id, group_id),
  FOREIGN KEY (block_id) REFERENCES course_blocks(id)  ON DELETE CASCADE,
  FOREIGN KEY (group_id) REFERENCES student_groups(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Configuração por instância: janelas de regime + dias online por programa.
-- day_of_week: 1=Segunda ... 7=Domingo (ISO).
-- ----------------------------------------------------------------------------
CREATE TABLE shift_windows (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  problem_id INT         NOT NULL,
  shift      VARCHAR(20) NOT NULL,
  start_time TIME        NOT NULL,
  end_time   TIME        NOT NULL,
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE programme_online_days (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  problem_id  INT         NOT NULL,
  programme   VARCHAR(40) NOT NULL,
  day_of_week TINYINT     NOT NULL,
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Cursos (entidade de configuração) + config por ano (regime, sábado, turnos).
-- ----------------------------------------------------------------------------
CREATE TABLE programmes (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  problem_id INT          NOT NULL,
  code       VARCHAR(40)  NOT NULL,
  name       VARCHAR(150) NOT NULL,
  years      INT          NOT NULL DEFAULT 3,
  max_daily_minutes INT,  -- limite de minutos de aulas/dia por turma do curso; NULL = sem limite
  UNIQUE (problem_id, code),
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE programme_years (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  programme_id INT         NOT NULL,
  year         INT         NOT NULL,
  period       VARCHAR(20) NOT NULL DEFAULT 'diurno',
  saturday     BOOLEAN     NOT NULL DEFAULT FALSE,
  num_turnos   INT         NOT NULL DEFAULT 1,
  turno_size   INT         NOT NULL DEFAULT 30,
  semanas_letivas INT      NOT NULL DEFAULT 13,  -- semanas do semestre
  UNIQUE (programme_id, year),
  FOREIGN KEY (programme_id) REFERENCES programmes(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Interrupções letivas (férias, feriados prolongados) — intervalos de datas.
-- ----------------------------------------------------------------------------
CREATE TABLE academic_breaks (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  problem_id INT         NOT NULL,
  label      VARCHAR(80) NOT NULL,
  start_date DATE        NOT NULL,
  end_date   DATE        NOT NULL,
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Horários gerados (soluções guardadas) + métricas de qualidade.
-- ----------------------------------------------------------------------------
-- As versões formam uma árvore via parent_id (ramos e cenários "e-se").
CREATE TABLE timetables (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  problem_id      INT NOT NULL,
  parent_id       INT,
  name            VARCHAR(150),
  kind            VARCHAR(20) NOT NULL DEFAULT 'generated',
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  hard_violations INT,
  soft_penalty    DECIMAL(10,2),
  placed          INT,
  total_events    INT,
  observacoes     TEXT,
  FOREIGN KEY (problem_id) REFERENCES problems(id)   ON DELETE CASCADE,
  FOREIGN KEY (parent_id)  REFERENCES timetables(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Colocações: espelham o Assignment do domínio (event_id + slot + sala).
-- event_id/room_id são os ids do domínio (strings), tornando cada versão um
-- snapshot autossuficiente, independente das FKs de disciplina/sala.
-- ----------------------------------------------------------------------------
CREATE TABLE assignments (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  timetable_id  INT         NOT NULL,
  event_id      VARCHAR(80) NOT NULL,
  room_id       VARCHAR(40) NOT NULL,
  day_of_week   TINYINT     NOT NULL,
  start_time    TIME        NOT NULL,
  end_time      TIME        NOT NULL,
  FOREIGN KEY (timetable_id) REFERENCES timetables(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Alterações de um cenário ("e-se"): recurso (sala/docente) indisponível num
-- intervalo de um dia. Aplicadas ao Problem base ao re-resolver o cenário.
-- ----------------------------------------------------------------------------
CREATE TABLE scenario_changes (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  timetable_id  INT         NOT NULL,
  kind          VARCHAR(30) NOT NULL,
  target_code   VARCHAR(40) NOT NULL,
  day_of_week   TINYINT     NOT NULL,
  start_time    TIME        NOT NULL,
  end_time      TIME        NOT NULL,
  FOREIGN KEY (timetable_id) REFERENCES timetables(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Índices úteis para consultas do frontend.
CREATE INDEX idx_rooms_problem       ON rooms(problem_id);
CREATE INDEX idx_instructors_problem ON instructors(problem_id);
CREATE INDEX idx_groups_problem      ON student_groups(problem_id);
CREATE INDEX idx_courses_problem     ON courses(problem_id);
CREATE INDEX idx_timetables_problem  ON timetables(problem_id);
CREATE INDEX idx_assignments_tt      ON assignments(timetable_id);
CREATE INDEX idx_scenario_changes_tt ON scenario_changes(timetable_id);
