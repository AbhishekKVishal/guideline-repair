"""Command line for version 2.

hybrid-repair set-api-key                    save your Gemini API key
hybrid-repair detect PATH                    trained model only; no LLM, changes nothing
hybrid-repair fix PATH                       model + LLM, fixes files in place
hybrid-repair sonar-report PATH --label L    scan with SonarQube and write a report
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from hybrid_repair.analysis.code_units import extract_units
from hybrid_repair.paths import SONAR_REPORTS_DIR
from hybrid_repair.repair.guidelines import rule_title
from hybrid_repair.repair.project_fixer import fix_project, iter_source_files
from hybrid_repair.runtime import (
    build_checker,
    build_llm,
    load_deployed_detector,
    new_report_dir,
    run_options,
)
from hybrid_repair.settings import load_settings

app = typer.Typer(add_completion=False, help=__doc__, no_args_is_help=True)
console = Console()

ProjectPath = Annotated[Path, typer.Argument(exists=True, file_okay=False, resolve_path=True)]


@app.command("set-api-key")
def set_api_key() -> None:
    """Save your Gemini API key (git-ignored, not echoed). Shared with v1's guideline-repair."""
    from guideline_repair.llm.gemini_api_key import save_api_key

    path = save_api_key(typer.prompt("Gemini API key", hide_input=True))
    console.print(f"Saved to {path}.")


@app.command()
def detect(
    path: ProjectPath,
    detector_kind: Annotated[
        str | None, typer.Option("--detector", help="tfidf or transformer")
    ] = None,
) -> None:
    """Show what the trained detector finds in each file. Uses no LLM and changes nothing."""
    detector = load_deployed_detector(detector_kind)
    options = run_options()
    table = Table("File", "Function", "Lines", "Rule", "p", "Guideline")
    for file_path, language in iter_source_files(
        path, options.languages, options.excluded_directories
    ):
        source = file_path.read_text(encoding="utf-8")
        for item in detector.detect(extract_units(source, language), language):
            table.add_row(
                file_path.relative_to(path).as_posix(),
                item.unit.name,
                f"{item.unit.start_line}-{item.unit.end_line}",
                item.rule_id,
                f"{item.probability:.2f}",
                rule_title(item.rule_id)[:70],
            )
    console.print(table)


@app.command()
def fix(
    path: ProjectPath,
    test_command: Annotated[
        str | None,
        typer.Option(help="Command that runs the project's tests, e.g. 'python -m pytest -q'."),
    ] = None,
    advisory: Annotated[bool, typer.Option(help="Report issues only; change no file.")] = False,
    no_model: Annotated[
        bool, typer.Option(help="Skip the trained detector (LLM review only).")
    ] = False,
    detector_kind: Annotated[
        str | None, typer.Option("--detector", help="tfidf or transformer")
    ] = None,
    no_checker: Annotated[
        bool, typer.Option(help="Skip the static checker and its re-check rounds.")
    ] = False,
) -> None:
    """Fix every source file in PATH, one at a time, with the detector, the LLM and the
    static checker."""
    detector = None if no_model else load_deployed_detector(detector_kind)
    checker = build_checker(False if no_checker else None)
    llm = build_llm()
    report_dir = new_report_dir(path)
    run = fix_project(
        path,
        detector,
        llm,
        run_options(test_command, advisory),
        report_dir,
        checker=checker,
    )
    console.print(f"{run.status_counts()} - report: {report_dir / 'fix_run.md'}")


@app.command("sonar-report")
def sonar_report(
    path: ProjectPath,
    label: Annotated[str, typer.Option(help="Name for this scan, e.g. before or after.")] = "scan",
    key: Annotated[str | None, typer.Option(help="SonarQube project key.")] = None,
) -> None:
    """Scan PATH with the project-local SonarQube and write a Markdown and JSON report."""
    from hybrid_repair.evaluation.sonar_comparison import scan_project, write_snapshot_report

    project_key = key or f"{path.name}-{label}"
    snapshot = scan_project(
        path, project_key, label, load_settings()["evaluation"]["sonar_exclusions"]
    )
    report = write_snapshot_report(snapshot, SONAR_REPORTS_DIR / path.name)
    console.print(f"{len(snapshot.issues)} issues - report: {report}")


if __name__ == "__main__":
    app()
