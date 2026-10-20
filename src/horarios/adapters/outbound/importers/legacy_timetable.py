"""Extração de um *template* de input normalizado a partir do horário recorrente da ESGTS.

O ficheiro de origem (folha ``HorariosPExcel``) é um horário já construído, com uma linha
por sessão e muita repetição. Esta ferramenta deriva dele um workbook **normalizado** (uma
folha por entidade: Salas, Docentes, Turmas, Disciplinas, ...) que o utilizador depois afina
à mão. As capacidades de sala e a dimensão das turmas não constam da origem e são **estimadas
por heurística**.

É um passo de migração de dados, distinto do importador do template (Iteração 1), que lerá o
workbook normalizado para construir um ``Problem``.
"""

from __future__ import annotations

import random
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

SOURCE_SHEET = "HorariosPExcel"

# Dia: numeração portuguesa do ficheiro (2=segunda ... 7=sábado) -> rótulo PT.
_DAY_PT: dict[int, str] = {2: "Seg", 3: "Ter", 4: "Qua", 5: "Qui", 6: "Sex", 7: "Sáb"}

# Limites de plausibilidade para a duração de uma sessão (minutos).
_MIN_DURATION = 1
_MAX_DURATION = 360

# Chave de agregação de uma disciplina: (disciplina, curso, ano, docente, turno).
_CourseKey = tuple[str, str, int | None, str, str | None]


# --------------------------------------------------------------------------- #
# Funções puras (parsing e heurísticas) — testáveis sem Excel.
# --------------------------------------------------------------------------- #
def clean_text(value: object) -> str | None:
    """Normaliza texto: ``None`` se vazio; senão trim e colapso de espaços."""
    if value is None:
        return None
    text = str(value).strip()
    text = re.sub(r"\s+", " ", text)
    return text or None


def as_int(value: object) -> int | None:
    """Converte para ``int`` quando possível (aceita float integral e dígitos)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def parse_time(value: object) -> time | None:
    """Parsing robusto de horas: aceita ``time``, ``datetime`` e strings sujas.

    Lida com formatos reais do ficheiro como ``'09:00'``, ``'9h:00'``, ``'08h30'``.
    """
    if isinstance(value, time):
        return value
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, str):
        s = value.strip().lower().replace("h", ":").replace(" ", "")
        match = re.match(r"^(\d{1,2})[:.]?(\d{2})?", s)
        if not match:
            return None
        hh = int(match.group(1))
        mm = int(match.group(2) or 0)
        if hh > 23 or mm > 59:
            return None
        return time(hh, mm)
    return None


def duration_minutes(start: time, end: time) -> int:
    """Duração em minutos entre dois ``time``, tratando a passagem da meia-noite.

    O Excel guarda a meia-noite como ``datetime`` às 00:00, pelo que um fim à meia-noite chega
    aqui como ``time(0, 0)``. Se o fim for anterior ao início (atravessa a meia-noite) soma-se
    24h, de modo que, por exemplo, 22:00->00:00 = 120 min em vez de -1320. Durações realmente
    implausíveis (ex.: 14:00->10:00 -> 1200 min) continuam a ser filtradas a jusante por
    ``_MAX_DURATION``.
    """
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    if minutes < 0:
        minutes += 24 * 60
    return minutes


def normalize_room_key(name: str) -> str:
    """Chave canónica de sala (maiúsculas, sem espaços) — funde ``SI2``/``Si2``."""
    return re.sub(r"\s+", "", name).upper()


def is_virtual_room(key: str) -> bool:
    return key in {"TEAMS", "ONLINE"}


def room_capacity(key: str, *, virtual: bool) -> int:
    """Capacidade estimada por tipo de sala (heurística — afinável pelo utilizador)."""
    if virtual:
        return 999
    if "LAB" in key:
        return 24
    if key.startswith("SI"):
        return 30
    if key.startswith(("AZB", "VFX")):
        return 20
    if re.fullmatch(r"M\d+", key):
        return 50
    if re.fullmatch(r"\d+\.\d+", key):
        return 40
    return 30


def room_features(key: str) -> list[str]:
    features: list[str] = []
    if "LAB" in key or key.startswith("SI"):
        features.append("computadores")
    if "LABR" in key:
        features.append("rede")
    return features


def group_code(programme: str, year: int | None, turno: str | None) -> str:
    """Código de turma a partir de curso + ano + turno (a identidade de uma turma)."""
    code = programme + (str(year) if year is not None else "")
    if turno:
        code += f"-{turno}"
    return code


def slugify(text: str) -> str:
    """Sigla a partir das iniciais das palavras (sem acentos), para códigos legíveis."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z0-9]+", ascii_text)
    abbr = "".join(w[0] for w in words[:4]).upper()
    return abbr or "X"


# --------------------------------------------------------------------------- #
# Estruturas de acumulação.
# --------------------------------------------------------------------------- #
@dataclass
class _CourseAgg:
    name: str
    programme: str
    year: int | None
    instructor: str
    turno: str | None
    durations: list[int] = field(default_factory=list)
    room_keys: list[str] = field(default_factory=list)


@dataclass
class ExtractionReport:
    """Resumo da extração, para feedback ao utilizador e auditoria na tese."""

    rooms: int = 0
    instructors: int = 0
    groups: int = 0
    courses: int = 0
    sessions_total: int = 0
    sessions_valid: int = 0
    invalid_rows: list[tuple[int, str]] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Extração.
# --------------------------------------------------------------------------- #
def extract_template(
    source: Path,
    output: Path,
    *,
    unavailability_seed: int | None = None,
    preferences_seed: int | None = None,
    online_seed: int = 2026,
    online_fraction: float = 1 / 3,
) -> ExtractionReport:
    """Lê o horário de origem e escreve um workbook de input normalizado em ``output``.

    Se ``unavailability_seed`` for indicado, simula indisponibilidades de docentes de forma
    determinística (reprodutível), para completar o dataset. Caso contrário, a folha
    ``Indisponibilidades`` fica vazia.
    """
    wb = openpyxl.load_workbook(source, data_only=True, read_only=True)
    if SOURCE_SHEET not in wb.sheetnames:
        raise ValueError(f"Folha '{SOURCE_SHEET}' não encontrada em {source}")
    ws = wb[SOURCE_SHEET]

    report = ExtractionReport()
    room_names: dict[str, Counter[str]] = defaultdict(Counter)
    room_virtual: dict[str, bool] = {}
    instructors: set[str] = set()
    courses: dict[_CourseKey, _CourseAgg] = {}

    for excel_row, raw in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(cell is not None for cell in raw):
            continue
        report.sessions_total += 1
        reason = _validate_and_accumulate(raw, room_names, room_virtual, instructors, courses)
        if reason is None:
            report.sessions_valid += 1
        else:
            report.invalid_rows.append((excel_row, reason))

    wb.close()

    instructor_codes = _assign_instructor_codes(instructors)
    codes = _discipline_codes(courses)
    group_rows, course_group = _derive_groups(courses, codes)
    online = _simulate_online(courses, codes, online_seed, online_fraction)
    unavailability = _simulate_unavailability(instructor_codes, unavailability_seed)
    preferences = _simulate_unavailability(instructor_codes, preferences_seed, fraction=0.5)
    _write_workbook(
        output,
        room_names,
        room_virtual,
        instructor_codes,
        codes,
        group_rows,
        course_group,
        online,
        courses,
        report,
        unavailability,
        preferences,
    )

    report.rooms = len(room_names)
    report.instructors = len(instructor_codes)
    report.groups = len(group_rows)
    report.courses = len(courses)
    return report


def _validate_and_accumulate(
    raw: tuple[object, ...],
    room_names: dict[str, Counter[str]],
    room_virtual: dict[str, bool],
    instructors: set[str],
    courses: dict[_CourseKey, _CourseAgg],
) -> str | None:
    """Valida uma linha; acumula se válida. Devolve o motivo de rejeição ou ``None``."""
    dia = as_int(raw[0]) if len(raw) > 0 else None
    disciplina = clean_text(raw[3]) if len(raw) > 3 else None
    curso = clean_text(raw[4]) if len(raw) > 4 else None
    ano = as_int(raw[5]) if len(raw) > 5 else None
    sala = clean_text(raw[6]) if len(raw) > 6 else None
    turno = clean_text(raw[7]) if len(raw) > 7 else None
    docente = clean_text(raw[8]) if len(raw) > 8 else None

    if dia not in _DAY_PT:
        return f"dia inválido ({raw[0]!r})"
    if not disciplina or not curso or not docente:
        return "disciplina, curso ou docente em falta"
    start = parse_time(raw[1]) if len(raw) > 1 else None
    end = parse_time(raw[2]) if len(raw) > 2 else None
    if start is None or end is None:
        return f"hora ilegível ({raw[1]!r}-{raw[2]!r})"
    dur = duration_minutes(start, end)
    if not (_MIN_DURATION <= dur <= _MAX_DURATION):
        return f"duração implausível ({dur} min)"

    if sala:
        key = normalize_room_key(sala)
        room_names[key][sala] += 1
        room_virtual[key] = is_virtual_room(key)
        room_key = key
    else:
        room_key = ""

    instructors.add(docente)

    ckey = (disciplina, curso, ano, docente, turno)
    agg = courses.get(ckey)
    if agg is None:
        agg = _CourseAgg(
            name=disciplina, programme=curso, year=ano, instructor=docente, turno=turno
        )
        courses[ckey] = agg
    agg.durations.append(dur)
    if room_key:
        agg.room_keys.append(room_key)
    return None


def _assign_instructor_codes(instructors: set[str]) -> dict[str, str]:
    """Atribui códigos D001.. por ordem alfabética do nome."""
    return {name: f"D{idx:03d}" for idx, name in enumerate(sorted(instructors), start=1)}


# Meios-dias típicos usados como blocos de indisponibilidade simulada.
_UNAVAIL_BLOCKS: tuple[tuple[str, str], ...] = (
    ("08:30", "13:00"),
    ("14:00", "18:00"),
    ("19:00", "23:00"),
)
_UNAVAIL_DAYS: tuple[str, ...] = ("Seg", "Ter", "Qua", "Qui", "Sex")


def _simulate_unavailability(
    instructor_codes: dict[str, str],
    seed: int | None,
    *,
    fraction: float = 0.3,
) -> list[tuple[str, str, str, str]]:
    """Gera indisponibilidades simuladas (docente, dia, início, fim), de forma determinística.

    Cerca de ``fraction`` dos docentes recebe 1 bloco (ocasionalmente 2). Vazio se ``seed`` é
    ``None``. Reprodutível para o mesmo ``seed`` (RNF de reprodutibilidade).
    """
    if seed is None:
        return []
    rng = random.Random(seed)
    rows: list[tuple[str, str, str, str]] = []
    for code in sorted(instructor_codes.values()):
        if rng.random() >= fraction:
            continue
        n_blocks = 1 if rng.random() < 0.8 else 2
        chosen: set[tuple[str, tuple[str, str]]] = set()
        while len(chosen) < n_blocks:
            chosen.add((rng.choice(_UNAVAIL_DAYS), rng.choice(_UNAVAIL_BLOCKS)))
        for day, (start, end) in sorted(chosen):
            rows.append((code, day, start, end))
    return rows


def _discipline_codes(
    courses: dict[tuple[str, str, int | None, str, str | None], _CourseAgg],
) -> dict[tuple[str, str, int | None, str, str | None], str]:
    """Gera códigos legíveis e únicos para cada disciplina (curso + sigla)."""
    used: set[str] = set()
    codes: dict[tuple[str, str, int | None, str, str | None], str] = {}
    for ckey, agg in sorted(courses.items(), key=lambda kv: (kv[1].programme, kv[1].name)):
        base = f"{agg.programme}-{slugify(agg.name)}"
        code = base
        n = 2
        while code in used:
            code = f"{base}{n}"
            n += 1
        used.add(code)
        codes[ckey] = code
    return codes


def _derive_groups(
    courses: dict[_CourseKey, _CourseAgg],
    codes: dict[_CourseKey, str],
) -> tuple[dict[str, tuple[str, int | None, str | None, str]], dict[_CourseKey, str]]:
    """Deriva as turmas e o mapa disciplina → turma(s).

    Licenciaturas (com Ano) partilham a coorte Curso+Ano+Turno. Uma disciplina de **nível ano**
    (turno em branco — tipicamente teórica) é atribuída a **todos os turnos** desse Curso+Ano:
    assim o conflito de turma (H2) apanha choques entre a teórica (todo o ano) e as práticas de
    cada turno, mas deixa as práticas de turnos diferentes em paralelo. Mestrados (sem Ano)
    recebem uma coorte por disciplina, evitando turmas-monstro impossíveis de escalonar.
    """
    turnos_by_year: dict[tuple[str, int], set[str]] = {}
    for agg in courses.values():
        if agg.year is not None and agg.turno:
            turnos_by_year.setdefault((agg.programme, agg.year), set()).add(agg.turno)

    group_rows: dict[str, tuple[str, int | None, str | None, str]] = {}
    course_group: dict[_CourseKey, str] = {}
    for ckey, agg in courses.items():
        if agg.year is None:
            gcode = f"T-{codes[ckey]}"
            group_rows.setdefault(gcode, (agg.programme, None, agg.turno, agg.name))
        elif agg.turno:
            gcode = group_code(agg.programme, agg.year, agg.turno)
            group_rows.setdefault(gcode, (agg.programme, agg.year, agg.turno, ""))
        else:
            turnos = sorted(turnos_by_year.get((agg.programme, agg.year), set()))
            if turnos:
                turno_codes: list[str] = []
                for turno in turnos:
                    tcode = group_code(agg.programme, agg.year, turno)
                    group_rows.setdefault(tcode, (agg.programme, agg.year, turno, ""))
                    turno_codes.append(tcode)
                gcode = ";".join(turno_codes)
            else:
                gcode = group_code(agg.programme, agg.year, None)
                group_rows.setdefault(gcode, (agg.programme, agg.year, None, ""))
        course_group[ckey] = gcode
    return group_rows, course_group


def _infer_features(agg: _CourseAgg) -> str:
    """Infere features requeridas pela disciplina a partir das salas historicamente usadas."""
    if not agg.room_keys:
        return ""
    computer = sum(1 for k in agg.room_keys if "LAB" in k or k.startswith("SI"))
    return "computadores" if computer * 2 > len(agg.room_keys) else ""


def _simulate_online(
    courses: dict[_CourseKey, _CourseAgg],
    codes: dict[_CourseKey, str],
    seed: int,
    fraction: float,
) -> set[_CourseKey]:
    """Marca ~``fraction`` das disciplinas de mestrado (sem Ano) como online, deterministicamente.

    Reflete que cerca de 1/3 das atividades letivas dos mestrados da ESGTS são online.
    """
    master_keys = sorted((k for k, a in courses.items() if a.year is None), key=lambda k: codes[k])
    rng = random.Random(seed)
    return {k for k in master_keys if rng.random() < fraction}


def _style_header(ws: object, ncols: int) -> None:
    bold = Font(bold=True)
    for col in range(1, ncols + 1):
        ws.cell(row=1, column=col).font = bold  # type: ignore[attr-defined]
    ws.freeze_panes = "A2"  # type: ignore[attr-defined]


def _write_workbook(
    output: Path,
    room_names: dict[str, Counter[str]],
    room_virtual: dict[str, bool],
    instructor_codes: dict[str, str],
    codes: dict[_CourseKey, str],
    group_rows: dict[str, tuple[str, int | None, str | None, str]],
    course_group: dict[_CourseKey, str],
    online: set[_CourseKey],
    courses: dict[_CourseKey, _CourseAgg],
    report: ExtractionReport,
    unavailability: list[tuple[str, str, str, str]],
    preferences: list[tuple[str, str, str, str]],
) -> None:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # Leiame
    info = wb.create_sheet("Leiame")
    for line in _LEIAME_LINES:
        info.append([line])

    # Salas
    salas = wb.create_sheet("Salas")
    salas.append(["Código", "Nome", "Capacidade", "Features", "Virtual"])
    for key in sorted(room_names):
        display = room_names[key].most_common(1)[0][0]
        virtual = room_virtual.get(key, False)
        salas.append(
            [
                key,
                display,
                room_capacity(key, virtual=virtual),
                ";".join(room_features(key)),
                "Sim" if virtual else "Não",
            ]
        )
    _style_header(salas, 5)

    # Docentes
    docentes = wb.create_sheet("Docentes")
    docentes.append(["Código", "Nome"])
    for name, code in sorted(instructor_codes.items(), key=lambda kv: kv[1]):
        docentes.append([code, name])
    _style_header(docentes, 2)

    # Indisponibilidades (vazia, para o utilizador preencher) — restrição H5
    indisp = wb.create_sheet("Indisponibilidades")
    indisp.append(["Docente", "Dia", "Início", "Fim"])
    for row in unavailability:
        indisp.append(list(row))
    _style_header(indisp, 4)

    # Preferências (soft S1) — slots preferidos do docente
    prefs = wb.create_sheet("Preferencias")
    prefs.append(["Docente", "Dia", "Início", "Fim"])
    for row in preferences:
        prefs.append(list(row))
    _style_header(prefs, 4)

    # Turmas
    turmas = wb.create_sheet("Turmas")
    turmas.append(["Código", "Curso", "Ano", "Turno", "Dimensão", "Nome"])
    for code in sorted(group_rows):
        programme, year, turno, name = group_rows[code]
        size = 25 if year is None else 30
        turmas.append([code, programme, year, turno or "", size, name])
    _style_header(turmas, 6)

    # Disciplinas
    disc = wb.create_sheet("Disciplinas")
    disc.append(
        [
            "Código",
            "Nome",
            "Curso",
            "Ano",
            "Docente",
            "Turmas",
            "SessõesSemana",
            "DuraçãoMin",
            "Online",
            "Tipo",
            "FeaturesRequeridas",
        ]
    )
    for ckey, agg in sorted(courses.items(), key=lambda kv: (kv[1].programme, kv[1].name)):
        dur = Counter(agg.durations).most_common(1)[0][0]
        is_online = ckey in online
        disc.append(
            [
                codes[ckey],
                agg.name,
                agg.programme,
                agg.year,
                instructor_codes[agg.instructor],
                course_group[ckey],
                len(agg.durations),
                dur,
                "Sim" if is_online else "Não",
                "",
                "" if is_online else _infer_features(agg),
            ]
        )
    _style_header(disc, 11)

    # Cursos (referência) — códigos de programa para o utilizador nomear
    cursos = wb.create_sheet("Cursos")
    cursos.append(["Código", "Nome"])
    for programme in sorted({row[0] for row in group_rows.values()}):
        cursos.append([programme, ""])
    _style_header(cursos, 2)

    # Relatório de linhas inválidas
    rel = wb.create_sheet("Relatorio")
    rel.append(["Linha", "Motivo"])
    for excel_row, reason in report.invalid_rows:
        rel.append([excel_row, reason])
    _style_header(rel, 2)

    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)


_LEIAME_LINES: tuple[str, ...] = (
    "Template de input de horários — gerado a partir do horário atual da ESGTS.",
    "",
    "Uma folha por entidade. As folhas referenciam-se por Código.",
    "",
    "Salas: Capacidade é ESTIMADA por heurística — reveja e corrija.",
    "Docentes: códigos D001.. gerados automaticamente.",
    "Indisponibilidades: preencha (Docente, Dia, Início, Fim) para a restrição H5.",
    "Turmas: identidade = Curso+Ano+Turno; Dimensão é estimada — corrija.",
    "Disciplinas: SessõesSemana e DuraçãoMin derivam do histórico; Tipo e Features são opcionais.",
    "Disciplinas.Online='Sim' -> sala virtual (não usa sala física). ~1/3 dos mestrados são online.",
    "Cursos: preencha o nome completo de cada programa (opcional).",
    "Relatorio: linhas do ficheiro original que não foram importadas (e porquê).",
    "",
    "Listas numa célula vão separadas por ';' (ex.: Features 'computadores;projetor').",
    "Dias: Seg, Ter, Qua, Qui, Sex, Sáb. Horas no formato HH:MM.",
)
