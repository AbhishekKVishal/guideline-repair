"""Walk a project directory and repair its files one at a time, in place.

Each original is copied into the run's report folder before it is replaced, so any change
can be undone. When a fix changes a function's parameters, the other files that call it,
tests included, are updated to match; if that fails, the fix is undone. If a test command is
given and passes before the run, it is rerun after each replaced file, and a fix that makes
it fail is undone straight away, callers included.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from hybrid_repair.analysis.code_units import extract_units, is_valid_syntax, language_for
from hybrid_repair.analysis.signatures import (
    Rename,
    SignatureChange,
    callers_need_update,
    convention_renames,
    signature_changes,
)
from hybrid_repair.analysis.static_checker import Checker
from hybrid_repair.detection.rule_detector import RuleDetectorBase
from hybrid_repair.domain import FileFixResult, TokenUsage
from hybrid_repair.llm.gemini_file_client import FileAttachment, LlmClient
from hybrid_repair.repair.file_fixer import fix_source, normalise_newlines, same_code
from hybrid_repair.repair.file_validation import caller_rejection_reasons
from hybrid_repair.repair.prompts import CALLER_SYSTEM, caller_update_prompt, extract_code

TEST_TIMEOUT_SECONDS = 900


@dataclass
class RunOptions:
    languages: dict[str, str]
    excluded_directories: list[str]
    max_attempts: int = 2
    max_file_lines: int = 1500
    test_command: str | None = None
    advisory: bool = False
    max_rounds: int = 1  # rewrite rounds per file while the static checker finds issues
    update_callers: bool = True
    # Never fixed, but searched for callers of functions whose parameters a fix changed.
    test_directories: list[str] = field(default_factory=lambda: ["tests", "test"])

    @property
    def caller_search_excluded(self) -> list[str]:
        return [item for item in self.excluded_directories if item not in self.test_directories]


@dataclass
class ProjectRun:
    project: str
    started: str
    report_dir: str
    files: list[FileFixResult] = field(default_factory=list)
    usage: TokenUsage = field(default_factory=TokenUsage)
    tests_before: bool | None = None
    tests_after: bool | None = None
    seconds: float = 0.0

    def status_counts(self) -> dict[str, int]:
        return dict(Counter(item.status for item in self.files))

    def to_dict(self) -> dict:
        return {
            "project": self.project,
            "started": self.started,
            "report_dir": self.report_dir,
            "seconds": round(self.seconds, 1),
            "tests_before": self.tests_before,
            "tests_after": self.tests_after,
            "status_counts": self.status_counts(),
            "model_issues": sum(len(item.model_issues) for item in self.files),
            "llm_issues": sum(len(item.llm_issues) for item in self.files),
            "linter_issues": sum(len(item.linter_issues) for item in self.files),
            "linter_issues_remaining": sum(len(item.remaining_issues) for item in self.files),
            "caller_updates": sorted({path for item in self.files for path in item.caller_updates}),
            "usage": self.usage.to_dict(),
            "files": [item.to_dict() for item in self.files],
        }


def iter_source_files(
    root: Path, languages: dict[str, str], excluded: list[str]
) -> Iterator[tuple[Path, str]]:
    """Source files in a stable order, skipping excluded directories."""
    excluded_names = set(excluded)
    for directory, subdirectories, files in os.walk(root):
        subdirectories[:] = sorted(item for item in subdirectories if item not in excluded_names)
        for name in sorted(files):
            path = Path(directory) / name
            language = language_for(path, languages)
            if language:
                yield path, language


def run_tests(command: str, cwd: Path) -> bool:
    completed = subprocess.run(
        command,
        shell=True,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=TEST_TIMEOUT_SECONDS,
        check=False,
    )
    return completed.returncode == 0


def write_atomically(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}.hybrid-repair.tmp")
    temporary.write_text(content, encoding="utf-8", newline="")
    os.replace(temporary, path)


def _keep_original(path: Path, root: Path, originals_dir: Path) -> None:
    """Copy the file into the originals folder unless an earlier change already did."""
    backup = originals_dir / path.relative_to(root).as_posix()
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)


def undo(touched: list[tuple[Path, str]]) -> None:
    for path, previous in reversed(touched):
        write_atomically(path, previous)


InterfaceChange = SignatureChange | Rename


def _definitions_text(source: str, language: str, changes: list[InterfaceChange]) -> str:
    names = set().union(*(change.definition_names for change in changes))
    # A renamed attribute's owner is the class: show the class.
    names |= {change.new.rsplit(".", 1)[0] for change in changes if isinstance(change, Rename)}
    units = [unit for unit in extract_units(source, language, min_lines=1) if unit.name in names]
    return "\n\n".join(unit.source for unit in units) if units else source[:6000]


def update_callers(
    root: Path,
    defining_path: Path,
    language: str,
    fixed_source: str,
    changes: list[InterfaceChange],
    llm: LlmClient,
    options: RunOptions,
    originals_dir: Path,
    result: FileFixResult,
) -> tuple[bool, list[tuple[Path, str]]]:
    """Update the calls in other files to match ``changes``. Returns whether every affected
    file was updated, and each changed file with its previous content, for undoing."""
    defining = defining_path.relative_to(root).as_posix()
    names = sorted({change.short_name for change in changes})
    descriptions = [change.describe() for change in changes]
    definitions = _definitions_text(fixed_source, language, changes)
    changed: list[tuple[Path, str]] = []
    for path, file_language in iter_source_files(
        root, options.languages, options.caller_search_excluded
    ):
        if file_language != language or path.resolve() == defining_path.resolve():
            continue
        previous = path.read_text(encoding="utf-8", newline="")
        if not any(change.affects(previous, language) for change in changes):
            continue
        relative = path.relative_to(root).as_posix()
        updated, rejection = None, ""
        for attempt in range(1, options.max_attempts + 1):
            reply = llm.generate(
                caller_update_prompt(language, defining, descriptions, definitions, rejection),
                CALLER_SYSTEM,
                attachment=FileAttachment(relative, previous),
            )
            result.usage.add(reply.usage)
            code = extract_code(reply.text) or ""
            candidate = normalise_newlines(previous, code) if code.strip() else ""
            if candidate and same_code(candidate, previous):
                updated = previous
                break
            reasons = caller_rejection_reasons(previous, candidate, language, names)
            if not reasons:
                updated = candidate
                break
            rejection = "; ".join(reasons)
            result.rejections.append(f"caller {relative}, attempt {attempt}: {rejection}")
        if updated is None:
            return False, changed
        if updated is previous:
            continue
        _keep_original(path, root, originals_dir)
        write_atomically(path, updated)
        changed.append((path, previous))
        result.caller_updates.append(relative)
    return True, changed


def fix_project(
    root: Path,
    detector: RuleDetectorBase | None,
    llm: LlmClient,
    options: RunOptions,
    report_dir: Path,
    progress: Callable[[str], None] = print,
    checker: Checker | None = None,
) -> ProjectRun:
    root = root.resolve()
    started = time.monotonic()
    run = ProjectRun(root.name, datetime.now().isoformat(timespec="seconds"), str(report_dir))
    originals_dir = report_dir / "originals"

    check_tests = False
    if options.test_command and not options.advisory:
        run.tests_before = run_tests(options.test_command, root)
        check_tests = run.tests_before
        if not check_tests:
            progress("Tests fail before any change, so they cannot be used to check fixes.")

    for path, language in iter_source_files(root, options.languages, options.excluded_directories):
        relative = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8", newline="")
        if len(source.splitlines()) > options.max_file_lines or not is_valid_syntax(
            source, language
        ):
            note = (
                "too large"
                if len(source.splitlines()) > options.max_file_lines
                else "does not parse"
            )
            run.files.append(FileFixResult(relative, language, "skipped", note=note))
            progress(f"{relative}: skipped ({note})")
            continue
        try:
            outcome = fix_source(
                source,
                relative,
                language,
                detector,
                llm,
                options.max_attempts,
                options.advisory,
                checker=checker,
                max_rounds=options.max_rounds,
                allow_renames=options.update_callers,
            )
        except Exception as error:  # A failed call must not lose the rest of the run.
            run.files.append(FileFixResult(relative, language, "error", note=str(error)[:500]))
            progress(f"{relative}: error ({error})")
            continue
        result = outcome.result
        if outcome.fixed_source is not None:
            _keep_original(path, root, originals_dir)
            write_atomically(path, outcome.fixed_source)
            touched: list[tuple[Path, str]] = [(path, source)]
            changes: list[InterfaceChange] = [
                *signature_changes(source, outcome.fixed_source, language),
                *(
                    convention_renames(source, outcome.fixed_source, language)
                    if options.update_callers
                    else []
                ),
            ]
            result.signature_changes = [change.describe() for change in changes]
            to_update = [
                change
                for change in changes
                if isinstance(change, Rename) or callers_need_update(change, language)
            ]
            callers_ok = True
            if to_update and options.update_callers:
                try:
                    callers_ok, changed = update_callers(
                        root,
                        path,
                        language,
                        outcome.fixed_source,
                        to_update,
                        llm,
                        options,
                        originals_dir,
                        result,
                    )
                except Exception as error:  # Undo the fix rather than leave callers broken.
                    callers_ok, changed = False, []
                    result.rejections.append(f"caller update failed: {str(error)[:300]}")
                touched += changed
            if not callers_ok:
                undo(touched)
                result.status = "reverted"
                result.note = "the callers of its changed functions could not be updated"
            elif check_tests and not run_tests(options.test_command, root):
                undo(touched)
                result.status = "reverted"
                result.note = "the project's tests failed with this fix, so it was undone"
        run.files.append(result)
        run.usage.add(result.usage)
        progress(
            f"{relative}: {result.status} "
            f"(model {len(result.model_issues)}, review {len(result.llm_issues)}, "
            f"linter {len(result.linter_issues)} -> {len(result.remaining_issues)}, "
            f"attempts {result.attempts})"
        )

    if options.test_command and not options.advisory:
        run.tests_after = run_tests(options.test_command, root)
    run.seconds = time.monotonic() - started
    write_run_report(run, report_dir)
    return run


def write_run_report(run: ProjectRun, report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "fix_run.json").write_text(json.dumps(run.to_dict(), indent=2), encoding="utf-8")
    lines = [
        f"# Hybrid repair of `{run.project}`",
        "",
        f"Started {run.started}; took {run.seconds:.0f} s. "
        f"LLM calls: {run.usage.calls} ({run.usage.cached_calls} from cache), "
        f"tokens in {run.usage.prompt_tokens:,}, out {run.usage.output_tokens:,}.",
        "",
    ]
    if run.tests_before is not None:
        lines += [
            f"Tests before: {'pass' if run.tests_before else 'fail'}; "
            f"after: {'pass' if run.tests_after else 'fail'}.",
            "",
        ]
    lines += [
        "| File | Status | Model issues | Review issues | Linter issues | Linter left | "
        "Rounds | Attempts |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in run.files:
        lines.append(
            f"| `{item.path}` | {item.status} | {len(item.model_issues)} | "
            f"{len(item.llm_issues)} | {len(item.linter_issues)} | "
            f"{len(item.remaining_issues)} | {len(item.rounds)} | {item.attempts} |"
        )
    for item in run.files:
        if not (
            item.model_issues
            or item.llm_issues
            or item.linter_issues
            or item.rejections
            or item.note
        ):
            continue
        lines += ["", f"## `{item.path}` ({item.status})", ""]
        for issue in [*item.model_issues, *item.llm_issues, *item.linter_issues]:
            where = (
                f"lines {issue.line}-{issue.end_line}" if issue.end_line else f"line {issue.line}"
            )
            confidence = f", p={issue.confidence:.2f}" if issue.confidence is not None else ""
            lines.append(
                f"- [{issue.source}] `{issue.rule_id}` {where}{confidence}: {issue.message}"
            )
        if item.rounds:
            lines.append(f"- Linter issues left after each round: {item.rounds}")
        lines += [
            f"- Still reported: `{issue.rule_id}` line {issue.line}: {issue.message}"
            for issue in item.remaining_issues
        ]
        lines += [f"- Changed signature: `{change}`" for change in item.signature_changes]
        lines += [f"- Updated caller: `{path}`" for path in item.caller_updates]
        lines += [f"- Rejected {reason}" for reason in item.rejections]
        if item.note:
            lines.append(f"- Note: {item.note}")
    (report_dir / "fix_run.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
