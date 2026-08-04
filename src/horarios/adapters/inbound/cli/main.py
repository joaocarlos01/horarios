"""Ponto de entrada da CLI.

Este módulo é o adapter inbound primário durante as Iterações 0-4. Na Iteração 5
será adicionada uma interface web como segundo adapter inbound, sem alterações
ao domínio nem aos use cases.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from horarios import __version__


def _configure_utf8_output() -> None:
    """Garante saída UTF-8 (acentos PT) mesmo em consolas Windows legacy (cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


@click.group()
@click.version_option(version=__version__, prog_name="horarios")
def cli() -> None:
    """Sistema Inteligente para Geração e Otimização Assistida de Horários Académicos."""
    from dotenv import load_dotenv

    load_dotenv()
    _configure_utf8_output()


@cli.command()
def hello() -> None:
    """Comando de fumo para validar a instalação do projeto."""
    click.echo("Horários CLI operacional. Iteração 0 em curso.")


@cli.command(name="extrair-template")
@click.argument("origem", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--saida",
    "-o",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("data/samples/horarios_input_template.xlsx"),
    show_default=True,
    help="Caminho do workbook de input normalizado a gerar.",
)
@click.option(
    "--simular-indisp/--sem-indisp",
    default=False,
    help="Simular indisponibilidades de docentes (determinístico) para completar o dataset.",
)
@click.option("--seed", type=int, default=42, show_default=True, help="Seed da simulação.")
def extrair_template(origem: Path, saida: Path, simular_indisp: bool, seed: int) -> None:
    """Gera um template de input normalizado a partir do horário recorrente da ESGTS."""
    from horarios.adapters.outbound.importers.legacy_timetable import extract_template

    report = extract_template(
        origem,
        saida,
        unavailability_seed=seed if simular_indisp else None,
        preferences_seed=seed + 1 if simular_indisp else None,
    )
    click.echo(f"Template escrito em: {saida}")
    click.echo(
        f"  Salas: {report.rooms} | Docentes: {report.instructors} | "
        f"Turmas: {report.groups} | Disciplinas: {report.courses}"
    )
    click.echo(
        f"  Sessões: {report.sessions_valid} válidas de {report.sessions_total} "
        f"({len(report.invalid_rows)} ignoradas — ver folha 'Relatorio')."
    )


@cli.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def importar(template: Path) -> None:
    """Lê um template normalizado e valida a instância (Problem) resultante."""
    from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter

    try:
        problem = ExcelTemplateImporter().import_problem(template)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(f"Instância importada de: {template}")
    click.echo(
        f"  Salas: {len(problem.rooms)} | Docentes: {len(problem.instructors)} | "
        f"Turmas: {len(problem.groups)} | Disciplinas: {len(problem.courses)} | "
        f"Eventos a agendar: {len(problem.events)}"
    )
    n_unavail = sum(len(i.unavailability) for i in problem.instructors)
    click.echo(f"  Indisponibilidades declaradas: {n_unavail}")


@cli.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--engine",
    "-e",
    default="greedy",
    show_default=True,
    help="Motor: greedy | hybrid | llm-direct | llm-codegen.",
)
def gerar(template: Path, engine: str) -> None:
    """Gera um horário a partir do template, com o motor escolhido."""
    from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
    from horarios.adapters.outbound.optimizers.generator_factory import make_generator
    from horarios.domain.services.evaluation import hard_violations, soft_penalty

    try:
        problem = ExcelTemplateImporter().import_problem(template)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    try:
        generator = make_generator(engine)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    result = generator.generate(problem)
    violations = hard_violations(result.timetable, problem)

    click.echo(f"Horário gerado ({engine}) a partir de: {template}")
    click.echo(
        f"  Eventos colocados: {result.placed}/{len(problem.events)} "
        f"({len(result.unplaced)} por colocar)."
    )
    click.echo(
        f"  Violações hard: {len(violations)} (0 = viável) | "
        f"Penalização soft: {soft_penalty(result.timetable, problem):.1f}"
    )


@cli.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--iteracoes", type=int, default=4000, show_default=True, help="Iterações do SA.")
def otimizar(template: Path, iteracoes: int) -> None:
    """Gera (greedy) e melhora (Simulated Annealing) um horário a partir do template."""
    from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
    from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
    from horarios.adapters.outbound.optimizers.simulated_annealing import (
        SimulatedAnnealingOptimizer,
    )
    from horarios.domain.services.evaluation import hard_violations, soft_penalty

    try:
        problem = ExcelTemplateImporter().import_problem(template)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    initial = GreedyConstructiveGenerator().generate(problem)
    result = SimulatedAnnealingOptimizer(max_iterations=iteracoes).optimize(
        problem, initial.timetable
    )
    violations = hard_violations(result.timetable, problem)

    click.echo(f"Otimização a partir de: {template}")
    click.echo(
        f"  Greedy:    {initial.placed}/{len(problem.events)} colocados | "
        f"penalização soft {soft_penalty(initial.timetable, problem):.1f}"
    )
    click.echo(
        f"  SA ({iteracoes} it): {result.placed}/{len(problem.events)} colocados | "
        f"penalização soft {result.soft_penalty:.1f}"
    )
    click.echo(f"  Violações hard: {len(violations)} (0 = horário viável).")


@cli.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--engines",
    default="greedy,hybrid,llm-direct,llm-codegen",
    show_default=True,
    help="Motores a comparar, separados por vírgula.",
)
@click.option("--runs", type=int, default=1, show_default=True, help="Execuções por motor.")
def comparar(template: Path, engines: str, runs: int) -> None:
    """Compara motores de geração (Greedy, Híbrido, Engine A, Engine B) na mesma instância."""
    from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
    from horarios.adapters.outbound.optimizers.generator_factory import make_generator
    from horarios.application.use_cases.engine_comparison import compare

    try:
        problem = ExcelTemplateImporter().import_problem(template)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    names = [name.strip() for name in engines.split(",") if name.strip()]
    try:
        engine_map = {name: make_generator(name) for name in names}
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(f"Comparação em {template} ({len(problem.events)} eventos, {runs} execução/ões):\n")
    reports = compare(problem, engine_map, runs=runs)

    header = f"{'Motor':<13}{'Viável':>8}{'Colocados':>11}{'Soft*':>8}{'Tempo(s)':>10}"
    click.echo(header)
    click.echo("-" * len(header))
    for report in reports:
        soft = f"{report.best_soft:.1f}" if report.best_soft is not None else "—"
        click.echo(
            f"{report.name:<13}{report.feasibility_rate * 100:>7.0f}%"
            f"{report.mean_placed:>11.1f}{soft:>8}{report.mean_seconds:>10.1f}"
        )
    click.echo("\n* Soft = melhor penalização entre execuções viáveis (— se nenhuma o foi).")


@cli.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--iteracoes", type=int, default=8000, show_default=True, help="Iterações do SA.")
def explicar(template: Path, iteracoes: int) -> None:
    """Gera, otimiza e produz um diagnóstico explicável do horário (camada XAI)."""
    from collections import Counter

    from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
    from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
    from horarios.adapters.outbound.optimizers.simulated_annealing import (
        SimulatedAnnealingOptimizer,
    )
    from horarios.domain.services.explanation import diagnose

    try:
        problem = ExcelTemplateImporter().import_problem(template)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    initial = GreedyConstructiveGenerator().generate(problem)
    result = SimulatedAnnealingOptimizer(max_iterations=iteracoes).optimize(
        problem, initial.timetable
    )
    report = diagnose(problem, result.timetable)

    click.echo("=== Diagnóstico do horário ===")
    click.echo(
        f"Viabilidade: {report.hard_violations} violações hard "
        f"({'VIÁVEL' if report.hard_violations == 0 else 'INVIÁVEL'})."
    )
    click.echo(f"Colocados: {report.placed}/{report.total_events}.")
    click.echo(f"\nPenalização soft total: {report.soft_total:.1f}")
    for item in report.soft_breakdown:
        click.echo(
            f"  [{item.constraint_id}] {item.description}: {item.penalty:.1f} ({item.count})"
        )

    if report.unplaced_reasons:
        click.echo(f"\nEventos não colocados: {len(report.unplaced_reasons)} — porquê:")
        grouped = Counter(r.reason for r in report.unplaced_reasons)
        for reason_name, count in grouped.most_common():
            click.echo(f"  {count}x {reason_name}")
        click.echo("\nExemplos (com relaxação sugerida):")
        for ur in report.unplaced_reasons[:5]:
            click.echo(f"  - {ur.detail}")
            click.echo(f"    -> {ur.suggestion}")


@cli.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--evento", default=None, help="Id do evento a justificar (ex.: INF-AED#1).")
@click.option("--iteracoes", type=int, default=8000, show_default=True, help="Iterações do SA.")
def justificar(template: Path, evento: str | None, iteracoes: int) -> None:
    """Justifica por que um evento ficou no slot/sala em que está (RF-7)."""
    from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
    from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
    from horarios.adapters.outbound.optimizers.simulated_annealing import (
        SimulatedAnnealingOptimizer,
    )
    from horarios.domain.services.explanation import explain_assignment

    try:
        problem = ExcelTemplateImporter().import_problem(template)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    initial = GreedyConstructiveGenerator().generate(problem)
    result = SimulatedAnnealingOptimizer(max_iterations=iteracoes).optimize(
        problem, initial.timetable
    )

    if evento is not None:
        targets = [evento]
    else:
        targets = [a.event_id for a in result.timetable.assignments[:3]]
        click.echo("(sem --evento: a mostrar 3 exemplos)\n")

    for event_id in targets:
        exp = explain_assignment(problem, result.timetable, event_id)
        click.echo(f"=== {event_id} ===")
        click.echo(exp.detail)
        if exp.placed:
            click.echo("Satisfaz:")
            for line in exp.satisfies:
                click.echo(f"  + {line}")
            click.echo("Compromissos (soft):")
            for line in exp.trade_offs:
                click.echo(f"  ~ {line}")
        else:
            click.echo(f"  -> {exp.trade_offs[0]}")
        click.echo("")


@cli.command()
@click.argument("template", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("pergunta", required=False)
@click.option("--iteracoes", type=int, default=6000, show_default=True, help="Iterações do SA.")
def perguntar(template: Path, pergunta: str | None, iteracoes: int) -> None:
    """Assistente conversacional sobre o horário (camada 3). Sem PERGUNTA, entra em modo diálogo."""
    from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
    from horarios.adapters.outbound.llm.factory import make_verbalizer
    from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
    from horarios.adapters.outbound.optimizers.simulated_annealing import (
        SimulatedAnnealingOptimizer,
    )
    from horarios.application.use_cases.assistant import Assistant

    try:
        problem = ExcelTemplateImporter().import_problem(template)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    initial = GreedyConstructiveGenerator().generate(problem)
    result = SimulatedAnnealingOptimizer(max_iterations=iteracoes).optimize(
        problem, initial.timetable
    )
    assistant = Assistant(problem, result.timetable, make_verbalizer())

    if pergunta is not None:
        click.echo(assistant.ask(pergunta))
        return

    click.echo("Assistente de horários. Faz uma pergunta (ou 'sair' para terminar).")
    while True:
        try:
            question = click.prompt("Tu", prompt_suffix=" > ")
        except (EOFError, click.Abort):
            break
        if question.strip().lower() in {"sair", "exit", "quit"}:
            break
        click.echo(f"Assistente: {assistant.ask(question)}\n")


@cli.command()
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", type=int, default=8000, show_default=True)
def servir(host: str, port: int) -> None:
    """Arranca a API HTTP (para o frontend Next.js). Docs em /docs."""
    import uvicorn

    from horarios.adapters.inbound.web.app import create_app

    click.echo(f"API em http://{host}:{port}  (documentação interativa em /docs)")
    uvicorn.run(create_app(), host=host, port=port)


@cli.command(name="criar-admin")
@click.option("--username", required=True, help="Nome de utilizador do administrador.")
@click.option("--password", required=True, help="Password (será guardada como hash bcrypt).")
def criar_admin(username: str, password: str) -> None:
    """Cria um utilizador administrador na base de dados."""
    from horarios.adapters.inbound.web.security import hash_password
    from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
    from horarios.adapters.outbound.persistence.sql.models import Base
    from horarios.adapters.outbound.persistence.sql.user_repository import SqlUserRepository

    engine = make_engine()
    Base.metadata.create_all(engine)
    repo = SqlUserRepository(make_session_factory(engine))
    if repo.get_by_username(username) is not None:
        raise click.ClickException(f"O utilizador '{username}' já existe.")
    repo.create(username, hash_password(password), role="admin")
    click.echo(f"Administrador '{username}' criado com sucesso.")


if __name__ == "__main__":
    cli()
