"""Command-line interface.

guideline-repair set-api-key                 save your Gemini API key
guideline-repair scan src/app.py             findings, highest priority first
guideline-repair repair path/to/project      repair on a dedicated git branch
guideline-repair ask src/app.py "Why ...?"   advisory mode; never changes the file
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from guideline_repair.analysis.composite import analyse_file, detect_language
from guideline_repair.domain import RankedFinding
from guideline_repair.llm.gemini_model import DEFAULT_MODEL
from guideline_repair.paths import MODELS_DIR

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)
console = Console()

ModelOption = Annotated[str, typer.Option(help="Gemini model name.")]


def _ranker():
    """The trained router if there is one; otherwise findings keep the analyser's order."""
    from guideline_repair.ranking.priority_router import DEFAULT_MODEL_PATH, PriorityRouter
    from guideline_repair.repair.project_repair import rank_without_model

    if DEFAULT_MODEL_PATH.exists():
        return PriorityRouter(DEFAULT_MODEL_PATH).rank
    console.print(f"[yellow]No trained model in {MODELS_DIR}; using analyser order.[/yellow]")
    return rank_without_model


@app.command("set-api-key")
def set_api_key() -> None:
    """Save your Gemini API key to .credentials/ (git-ignored). The key is not echoed."""
    from guideline_repair.llm.gemini_api_key import save_api_key

    path = save_api_key(typer.prompt("Gemini API key", hide_input=True))
    console.print(f"[green]Saved to {path}.[/green]")


@app.command("forget-api-key")
def forget_api_key() -> None:
    """Delete the saved Gemini API key."""
    from guideline_repair.llm.gemini_api_key import forget_api_key as remove_key

    console.print("Deleted." if remove_key() else "No saved key.")


@app.command()
def models() -> None:
    """List the Gemini models your API key can use."""
    from guideline_repair.llm.gemini_api_key import ApiKeyMissingError
    from guideline_repair.llm.gemini_model import list_available_models

    try:
        names = list_available_models()
    except ApiKeyMissingError as error:
        console.print(str(error), markup=False)
        raise typer.Exit(1) from error
    for name in names:
        console.print(name, markup=False)


@app.command()
def scan(path: Path) -> None:
    """Report guideline violations in one file, highest priority first. Uses no LLM."""
    if detect_language(path) is None:
        console.print(f"[red]Unsupported file type: {path}[/red]")
        raise typer.Exit(2)
    findings = analyse_file(path, path.name)
    ranked: list[RankedFinding] = _ranker()(path, findings)
    table = Table(title=f"{path.name}: {len(ranked)} findings")
    for column in ("Priority", "Line", "Rule", "Tool", "Symbol", "Message"):
        table.add_column(column)
    for item in ranked:
        finding = item.finding
        table.add_row(
            f"{item.priority:.2f}",
            str(finding.line),
            finding.rule_id,
            finding.tool,
            finding.symbol,
            finding.message,
        )
    console.print(table)


@app.command()
def repair(
    project: Path,
    model: ModelOption = DEFAULT_MODEL,
    python: Annotated[
        Path | None, typer.Option(help="Interpreter that has the project's test dependencies.")
    ] = None,
    threshold: Annotated[
        float, typer.Option(help="Repair only findings at or above this predicted priority.")
    ] = 0.5,
    no_router: Annotated[bool, typer.Option(help="Send every finding to the LLM.")] = False,
    max_files: Annotated[int | None, typer.Option(help="Stop after this many files.")] = None,
    report_dir: Annotated[Path, typer.Option(help="Where to write the two reports.")] = Path(
        "guideline_repair_reports"
    ),
) -> None:
    """Analyse, rank and repair a project file by file, on a dedicated git branch."""
    from guideline_repair.llm.gemini_model import build_gemini_model
    from guideline_repair.llm.usage_tracking import ModelCallTracker
    from guideline_repair.repair.git_workspace import GitWorkspace, GitWorkspaceError
    from guideline_repair.repair.project_repair import ProjectRepairRun, RepairOptions
    from guideline_repair.repair.repair_reports import render_repair_report, write_reports
    from guideline_repair.repair.test_runner import PytestRunner

    workspace = GitWorkspace(project.resolve())
    run = ProjectRepairRun(
        project_dir=project.resolve(),
        model=build_gemini_model(model),
        ranker=_ranker(),
        options=RepairOptions(
            use_router=not no_router, priority_threshold=threshold, max_files=max_files
        ),
        workspace=workspace,
        test_runner=PytestRunner(python, project.resolve()) if python else None,
        tracker=ModelCallTracker(namespace="cli"),
    )
    if python is None:
        console.print(
            "[yellow]No --python given: repairs are checked statically, but tests are not "
            "run.[/yellow]"
        )
    try:
        outcomes = run.run(lambda item: console.print(f"{item.path}: {item.status}"))
    except GitWorkspaceError as error:
        console.print(f"[red]{error}[/red]")
        raise typer.Exit(1) from error
    write_reports(outcomes, report_dir)
    console.print(Markdown(render_repair_report(outcomes)))
    console.print(f"Repairs are on branch [bold]{workspace.branch_name}[/bold].")
    console.print(f"Reports are in {report_dir}.")


@app.command()
def ask(
    path: Path,
    question: str = "Where did I go wrong in this file, and why?",
    model: ModelOption = DEFAULT_MODEL,
) -> None:
    """Advisory mode: answer a question about one file. The file is never modified."""
    from guideline_repair.agents.advisory_agent import answer_question
    from guideline_repair.llm.gemini_model import build_gemini_model
    from guideline_repair.llm.usage_tracking import ModelCallTracker

    answer = answer_question(
        path, question, build_gemini_model(model), ModelCallTracker(namespace="cli")
    )
    console.print(Markdown(answer.answer))
    if not answer.is_grounded:
        console.print(
            "[yellow]This answer's citations do not exactly match the analyser's verdict: "
            f"cited {sorted(answer.cited_rules)}, found {sorted(answer.pipeline_rules)}.[/yellow]"
        )


if __name__ == "__main__":
    app()
