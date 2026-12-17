"""Language dispatch across the analysers."""

from __future__ import annotations

from pathlib import Path

from guideline_repair.analysis.javascript_analyser import run_eslint
from guideline_repair.analysis.python_analysers import analyse_python_file
from guideline_repair.domain import LANGUAGE_BY_SUFFIX, Finding, Language


def detect_language(path: Path) -> Language | None:
    return LANGUAGE_BY_SUFFIX.get(path.suffix.lower())


def analyse_file(path: Path, display_path: str | None = None) -> list[Finding]:
    """Run every analyser relevant to the file's language."""
    language = detect_language(path)
    if language is Language.PYTHON:
        return analyse_python_file(path, display_path)
    if language is Language.JAVASCRIPT:
        return run_eslint(path, display_path)
    raise ValueError(f"Unsupported file type: {path}")
