"""Wrappers around ruff (maintainability), bandit (security) and radon (complexity)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from radon.complexity import cc_visit

from guideline_repair.analysis.python_symbols import SymbolLocator
from guideline_repair.domain import MODULE_SYMBOL, Finding

RUFF_SELECT = "E,F,W,C90,N,B,UP,SIM,ARG,PL,RET,PIE,RSE,TRY,ERA,C4,A"
RUFF_LINE_LENGTH = 100
MCCABE_LIMIT = 10
SUBPROCESS_TIMEOUT_SECONDS = 120

_RUFF_SEVERITY_BY_PREFIX = {
    "F": "MAJOR",
    "B": "MAJOR",
    "PLE": "MAJOR",
    "C90": "MAJOR",
    "PLR": "MAJOR",
    "E": "MINOR",
    "W": "MINOR",
    "N": "MINOR",
    "UP": "MINOR",
    "SIM": "MINOR",
}
_BANDIT_SEVERITY = {"HIGH": "CRITICAL", "MEDIUM": "MAJOR", "LOW": "MINOR"}


def _severity_for_ruff(code: str) -> str:
    for prefix, severity in _RUFF_SEVERITY_BY_PREFIX.items():
        if code.startswith(prefix):
            return severity
    return "MINOR"


def _locator_for(path: Path) -> SymbolLocator | None:
    try:
        return SymbolLocator.from_source(path.read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, ValueError):
        return None


def _symbol(locator: SymbolLocator | None, line: int) -> str:
    return locator.symbol_at(line) if locator else MODULE_SYMBOL


def run_ruff(path: Path, display_path: str | None = None) -> list[Finding]:
    """Run ruff in isolated mode so a subject project's own config cannot hide findings."""
    command = [
        sys.executable,
        "-m",
        "ruff",
        "check",
        "--isolated",
        "--no-cache",
        "--output-format=json",
        f"--select={RUFF_SELECT}",
        f"--line-length={RUFF_LINE_LENGTH}",
        "--exit-zero",
        str(path),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"ruff failed on {path}: {completed.stderr.strip()}")
    locator = _locator_for(path)
    findings: list[Finding] = []
    for item in json.loads(completed.stdout or "[]"):
        code = item.get("code") or "invalid-syntax"
        line = item["location"]["row"]
        findings.append(
            Finding(
                tool="ruff",
                rule_id=code,
                message=item["message"],
                path=display_path or str(path),
                line=line,
                end_line=item["end_location"]["row"],
                column=item["location"]["column"],
                severity=_severity_for_ruff(code),
                symbol=_symbol(locator, line),
            )
        )
    return findings


def run_bandit(path: Path, display_path: str | None = None) -> list[Finding]:
    command = [sys.executable, "-m", "bandit", "-f", "json", "-q", "--exit-zero", str(path)]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
        check=False,
    )
    if completed.returncode != 0 or not completed.stdout.strip():
        raise RuntimeError(f"bandit failed on {path}: {completed.stderr.strip()}")
    locator = _locator_for(path)
    payload = json.loads(completed.stdout)
    findings: list[Finding] = []
    for item in payload.get("results", []):
        line = item["line_number"]
        findings.append(
            Finding(
                tool="bandit",
                rule_id=item["test_id"],
                message=item["issue_text"],
                path=display_path or str(path),
                line=line,
                severity=_BANDIT_SEVERITY.get(item["issue_severity"], "MINOR"),
                symbol=_symbol(locator, line),
            )
        )
    return findings


def run_radon(path: Path, display_path: str | None = None) -> list[Finding]:
    """Flag blocks whose cyclomatic complexity exceeds the conventional limit of 10."""
    source = path.read_text(encoding="utf-8", errors="replace")
    try:
        blocks = cc_visit(source)
    except (SyntaxError, ValueError):
        return []
    locator = _locator_for(path)
    findings: list[Finding] = []

    def add(block: object) -> None:
        complexity = getattr(block, "complexity", 0)
        if complexity <= MCCABE_LIMIT:
            return
        line = block.lineno  # type: ignore[attr-defined]
        findings.append(
            Finding(
                tool="radon",
                rule_id="RADON-CC",
                message=(
                    f"'{block.name}' has cyclomatic complexity {complexity} "  # type: ignore[attr-defined]
                    f"(limit {MCCABE_LIMIT})"
                ),
                path=display_path or str(path),
                line=line,
                end_line=block.endline,  # type: ignore[attr-defined]
                severity="MAJOR",
                symbol=_symbol(locator, line),
            )
        )

    for block in blocks:
        # Class blocks aggregate their methods; methods are also listed at the top
        # level by cc_visit, so reporting the class too would double-count them.
        if type(block).__name__ == "Function":
            add(block)
    return findings


def cyclomatic_complexity_total(source: str) -> int:
    """Summed function complexity, used for the before/after radon deltas of RQ3."""
    try:
        return sum(
            block.complexity for block in cc_visit(source) if type(block).__name__ == "Function"
        )
    except (SyntaxError, ValueError):
        return 0


def analyse_python_file(path: Path, display_path: str | None = None) -> list[Finding]:
    return [
        *run_ruff(path, display_path),
        *run_bandit(path, display_path),
        *run_radon(path, display_path),
    ]
