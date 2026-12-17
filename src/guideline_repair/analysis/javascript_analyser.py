"""Wrapper around ESLint with the SonarJS plugin, installed locally under ``.tools/eslint``."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from guideline_repair.analysis.javascript_syntax import locate_javascript_symbol
from guideline_repair.domain import Finding
from guideline_repair.paths import TOOLS_DIR

ESLINT_HOME = TOOLS_DIR / "eslint"
ESLINT_CONFIG = ESLINT_HOME / "eslint.config.mjs"
ESLINT_ENTRY = ESLINT_HOME / "node_modules" / "eslint" / "bin" / "eslint.js"
SUBPROCESS_TIMEOUT_SECONDS = 120
_SEVERITY = {2: "MAJOR", 1: "MINOR"}


class ESLintUnavailableError(RuntimeError):
    """Raised when Node.js or the local ESLint install is missing."""


def eslint_directory_messages(directory: Path) -> dict[Path, list[dict]]:
    """Lint a whole directory in one process, far faster than one Node start per file."""
    node = shutil.which("node")
    if node is None or not ESLINT_ENTRY.exists():
        raise ESLintUnavailableError(
            "ESLint is not installed; run: python scripts/install_portable_tools.py eslint"
        )
    completed = subprocess.run(
        [node, str(ESLINT_ENTRY), "--config", str(ESLINT_CONFIG), "--format", "json", "."],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=directory.resolve(),
    )
    if completed.returncode not in (0, 1):
        raise RuntimeError(f"ESLint failed on {directory}: {completed.stderr.strip()[:2000]}")
    return {
        Path(result["filePath"]): result.get("messages", [])
        for result in json.loads(completed.stdout or "[]")
    }


def run_eslint(path: Path, display_path: str | None = None) -> list[Finding]:
    node = shutil.which("node")
    if node is None or not ESLINT_ENTRY.exists():
        raise ESLintUnavailableError(
            "ESLint is not installed; run: python scripts/install_portable_tools.py eslint"
        )
    resolved = path.resolve()
    completed = subprocess.run(
        [
            node,
            str(ESLINT_ENTRY),
            "--config",
            str(ESLINT_CONFIG),
            "--format",
            "json",
            resolved.name,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
        check=False,
        # ESLint skips anything outside its working directory, reporting the file as clean.
        cwd=resolved.parent,
    )
    # ESLint exits 1 when it finds violations and 2 when it fails to run.
    if completed.returncode not in (0, 1):
        raise RuntimeError(f"ESLint failed on {path}: {completed.stderr.strip()}")
    source = path.read_text(encoding="utf-8", errors="replace")
    findings: list[Finding] = []
    for result in json.loads(completed.stdout or "[]"):
        for message in result.get("messages", []):
            if "File ignored" in message.get("message", ""):
                # A silently skipped file would look clean and corrupt every result built on it.
                raise RuntimeError(f"ESLint ignored {path}: {message['message']}")
            line = message.get("line", 1)
            findings.append(
                Finding(
                    tool="eslint",
                    rule_id=message.get("ruleId") or "parse-error",
                    message=message["message"],
                    path=display_path or str(path),
                    line=line,
                    end_line=message.get("endLine"),
                    column=message.get("column"),
                    severity=_SEVERITY.get(message.get("severity", 1), "MINOR"),
                    symbol=locate_javascript_symbol(source, line),
                )
            )
    return findings
