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
DROP TABLE IF EXISTS assignments;
DROP TABLE IF EXISTS timetables;
DROP TABLE IF EXISTS course_groups;
DROP TABLE IF EXISTS courses;
DROP TABLE IF EXISTS student_groups;
DROP TABLE IF EXISTS instructor_slots;
DROP TABLE IF EXISTS instructors;
DROP TABLE IF EXISTS rooms;
DROP TABLE IF EXISTS problems;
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
-- Instância / problema. Cada import de Excel cria (ou atualiza) um problema;
-- todas as entidades abaixo pertencem a um problema.
-- ----------------------------------------------------------------------------
CREATE TABLE problems (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(150) NOT NULL,
  description VARCHAR(255),
  created_at  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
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
  weekly_sessions   INT          NOT NULL DEFAULT 1,
  session_minutes   INT          NOT NULL DEFAULT 60,
  online            BOOLEAN      NOT NULL DEFAULT FALSE,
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
-- Horários gerados (soluções guardadas) + métricas de qualidade.
-- ----------------------------------------------------------------------------
CREATE TABLE timetables (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  problem_id      INT NOT NULL,
  name            VARCHAR(150),
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  hard_violations INT,
  soft_penalty    DECIMAL(10,2),
  placed          INT,
  total_events    INT,
  FOREIGN KEY (problem_id) REFERENCES problems(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- Colocações: uma sessão agendada (disciplina + índice) num slot e sala.
-- room_id pode ser NULL se a sala for removida; sessões online usam sala virtual.
-- ----------------------------------------------------------------------------
CREATE TABLE assignments (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  timetable_id  INT     NOT NULL,
  course_id     INT     NOT NULL,
  session_index INT     NOT NULL,
  room_id       INT,
  day_of_week   TINYINT NOT NULL,
  start_time    TIME    NOT NULL,
  end_time      TIME    NOT NULL,
  FOREIGN KEY (timetable_id) REFERENCES timetables(id) ON DELETE CASCADE,
  FOREIGN KEY (course_id)    REFERENCES courses(id)    ON DELETE CASCADE,
  FOREIGN KEY (room_id)      REFERENCES rooms(id)      ON DELETE SET NULL
) ENGINE=InnoDB;

-- Índices úteis para consultas do frontend.
CREATE INDEX idx_rooms_problem       ON rooms(problem_id);
CREATE INDEX idx_instructors_problem ON instructors(problem_id);
CREATE INDEX idx_groups_problem      ON student_groups(problem_id);
CREATE INDEX idx_courses_problem     ON courses(problem_id);
CREATE INDEX idx_assignments_tt      ON assignments(timetable_id);
