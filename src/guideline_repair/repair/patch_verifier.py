"""The deterministic gate between a model's output and the project's files."""

from __future__ import annotations

import ast
import os
import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from guideline_repair.analysis.composite import analyse_file
from guideline_repair.analysis.javascript_syntax import has_syntax_error
from guideline_repair.domain import (
    Finding,
    FindingDelta,
    Language,
    VerificationResult,
    compare_findings,
)
from guideline_repair.repair.patch_guards import added_suppressions, removed_functionality
from guideline_repair.repair.test_runner import PytestRunner, TestRunResult, new_failures


def parse_error(source: str, language: Language) -> str | None:
    """Return a description of the syntax error, or None when the source parses."""
    if language is Language.PYTHON:
        try:
            ast.parse(source)
        except (SyntaxError, ValueError) as error:
            return str(error)
        return None
    return "tree-sitter reported a syntax error" if has_syntax_error(source) else None


def write_atomically(path: Path, content: str) -> None:
    """Replace a file in one step, so a crash cannot leave a half-written source file."""
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if path.exists():
            shutil.copymode(path, temporary)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


@dataclass
class PatchVerifier:
    """Check a candidate through parsing, guards, re-analysis and tests, cheapest first.

    Args:
        require_improvement: reject patches that fix none of the targeted findings or
            add new ones. Only the analysers in the loop can be checked here; SonarQube
            findings are judged by the amortised project scans in Stage 3.
    """

    test_runner: PytestRunner | None = None
    baseline_tests: TestRunResult | None = None
    require_improvement: bool = True

    def verify(
        self,
        file_path: Path,
        display_path: str,
        language: Language,
        original: str,
        candidate: str,
        findings_before: Sequence[Finding],
        targeted: Sequence[Finding],
    ) -> VerificationResult:
        error = parse_error(candidate, language)
        if error:
            return VerificationResult(False, "parse", error)

        # SonarQube targets cannot be re-checked here, so without this a no-op would pass.
        if candidate.strip() == original.strip():
            return VerificationResult(False, "unchanged", "The file was returned unchanged.")

        suppressions = added_suppressions(original, candidate)
        if suppressions:
            return VerificationResult(False, "suppression", ", ".join(suppressions))

        removed = removed_functionality(original, candidate, language)
        if removed:
            return VerificationResult(False, "functionality_removed", removed)

        delta = self._reanalyse(file_path, display_path, candidate, findings_before)
        if self.require_improvement:
            problem = self._improvement_problem(delta, targeted)
            if problem:
                return VerificationResult(False, "new_findings", problem, delta)

        if self.test_runner is not None and self.baseline_tests is not None:
            failures = self._run_tests_with(file_path, candidate, original)
            if failures:
                listing = "\n".join(failures[:20])
                return VerificationResult(False, "tests", listing, delta)

        return VerificationResult(True, "accepted", "", delta)

    def _reanalyse(
        self,
        file_path: Path,
        display_path: str,
        candidate: str,
        findings_before: Sequence[Finding],
    ) -> FindingDelta:
        """Analyse the candidate in a scratch copy so the project stays untouched."""
        with tempfile.TemporaryDirectory() as temporary:
            scratch = Path(temporary) / file_path.name
            scratch.write_text(candidate, encoding="utf-8", newline="")
            findings_after = analyse_file(scratch, display_path)
        return compare_findings(findings_before, findings_after)

    @staticmethod
    def _improvement_problem(delta: FindingDelta, targeted: Sequence[Finding]) -> str | None:
        if delta.introduced:
            return "New findings:\n" + "\n".join(
                f"- line {item.line}: [{item.rule_id}] {item.message}" for item in delta.introduced
            )
        # A SonarQube target cannot be judged in the loop (its scans are amortised per project),
        # so "fixed nothing" can only be concluded when every target is checkable here.
        if targeted and all(item.tool != "sonarqube" for item in targeted) and not delta.fixed:
            return "None of the targeted findings were fixed."
        return None

    def _run_tests_with(self, file_path: Path, candidate: str, original: str) -> list[str]:
        """Swap the candidate in for a test run, restoring the original afterwards."""
        assert self.test_runner is not None and self.baseline_tests is not None
        write_atomically(file_path, candidate)
        try:
            current = self.test_runner.run()
        finally:
            write_atomically(file_path, original)
        return new_failures(self.baseline_tests, current)
