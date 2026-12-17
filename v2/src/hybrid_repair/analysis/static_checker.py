"""The static checker the repair runs on a file before and after each LLM rewrite.

ESLint (with SonarJS, unicorn and typescript-eslint rules) checks JavaScript. Ruff, with
flake8-bandit's security rules, plus version 2's own SonarQube rule checks check Python.
Each finding becomes an ``Issue`` from ``LINTER_SOURCE``. The checker's findings on
the original file join the detector's and the review's issues, and its findings on each
rewrite are sent back to the LLM until the file is clean or stops improving.

SonarQube is not used here: it stays the independent before/after measure.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

from hybrid_repair.analysis import python_extra_checks, python_rule_checks
from hybrid_repair.analysis.code_units import JAVASCRIPT, PYTHON
from hybrid_repair.domain import LINTER_SOURCE, Issue
from hybrid_repair.paths import CONFIG_DIR, REPOSITORY_ROOT

ESLINT_HOME = REPOSITORY_ROOT / ".tools" / "eslint-repair"
ESLINT_ENTRY = ESLINT_HOME / "node_modules" / "eslint" / "bin" / "eslint.js"
ESLINT_CONFIG_SOURCE = CONFIG_DIR / "eslint_repair.config.mjs"
# Files are linted inside this TypeScript project, because prefer-optional-chain needs types.
WORK_DIR_NAME = "work"
TSCONFIG = {
    "compilerOptions": {
        "allowJs": True,
        "checkJs": False,
        "noEmit": True,
        "target": "ES2022",
        "module": "ES2022",
        "moduleResolution": "bundler",
        "types": [],
    },
    "include": [f"{WORK_DIR_NAME}/*"],
}
TIMEOUT_SECONDS = 180

# ruff rules matching the Python guideline families SonarQube checks: naming, unused code,
# simplifiable statements (all of flake8-simplify), commented-out code, TODOs, broad
# exception handling, complexity, needless temporaries and shadowed builtins. Line length and
# import order are left out.
_RUFF_QUALITY = "F,E7,E9,N8,B,SIM,ARG,ERA,FIX,BLE001,S110,S112,TRY002,C901,RET504,PLR0913,A001,A002"
# flake8-bandit rules matching SonarQube's Python security rules: hard-coded passwords (S2068),
# exec/eval (S1523), file permissions (S2612), temp files (S5443, S5445), pickle and yaml
# (S5135-like deserialisation), weak ciphers and keys (S5547, S5542, S4426), weak random
# (S2245), weak hashes (S4790), disabled certificate checks and weak TLS (S4830, S5527,
# S4423), shell commands (S4721), SQL built from strings (S2077), Flask debug (S4507) and
# Jinja autoescape (S5247).
_RUFF_SECURITY = (
    "S102,S103,S105,S106,S107,S108,S201,S301,S304,S305,S306,S307,S311,S323,S324,"
    "S501,S502,S503,S504,S505,S506,S602,S604,S605,S608,S701"
)
DEFAULT_RUFF_SELECT = f"{_RUFF_QUALITY},{_RUFF_SECURITY}"
DEFAULT_RUFF_OPTIONS = ("lint.mccabe.max-complexity=10", "lint.pylint.max-args=13")
# SonarQube rules from version 2's own Python rule checker (see python_rule_checks.py): the
# checks label cleaning trusted, plus S116, which implements SonarQube's default format but
# was not trusted only because the dataset rarely recorded it. S125, S1066 and S4144 are left
# to ruff (ERA001, SIM102) or out, being the least precise.
RULE_CHECKS = frozenset(
    {
        "python:S100", "python:S107", "python:S108", "python:S112", "python:S1134",
        "python:S1135", "python:S1143", "python:S116", "python:S117", "python:S1172",
        "python:S1186", "python:S1192", "python:S1226", "python:S1244", "python:S1481",
        "python:S1542", "python:S1763", "python:S1940", "python:S3626", "python:S3776",
        "python:S5603", "python:S5754", "python:S5799", "python:S5806", "python:S905",
    }
)  # fmt: skip

Checker = Callable[[str, str, str], list[Issue]]


class StaticCheckerUnavailableError(RuntimeError):
    """Node.js, the repair ESLint install or ruff is missing."""


def _prepare_eslint() -> Path:
    if shutil.which("node") is None or not ESLINT_ENTRY.exists():
        raise StaticCheckerUnavailableError(
            "The repair checker's ESLint is not installed; run: "
            "python scripts/install_portable_tools.py eslint-repair"
        )
    config = ESLINT_HOME / "eslint.config.mjs"
    wanted = ESLINT_CONFIG_SOURCE.read_text(encoding="utf-8")
    if not config.exists() or config.read_text(encoding="utf-8") != wanted:
        config.write_text(wanted, encoding="utf-8")
    tsconfig = ESLINT_HOME / "tsconfig.json"
    tsconfig_text = json.dumps(TSCONFIG, indent=2) + "\n"
    if not tsconfig.exists() or tsconfig.read_text(encoding="utf-8") != tsconfig_text:
        tsconfig.write_text(tsconfig_text, encoding="utf-8")
    work = ESLINT_HOME / WORK_DIR_NAME
    work.mkdir(exist_ok=True)
    return work


def run_eslint(source: str, file_name: str) -> list[Issue]:
    work = _prepare_eslint()
    suffix = Path(file_name).suffix or ".js"
    path = work / f"{uuid.uuid4().hex}{suffix}"
    path.write_text(source, encoding="utf-8", newline="")
    try:
        completed = subprocess.run(
            [
                shutil.which("node") or "node",
                str(ESLINT_ENTRY),
                "--format",
                "json",
                f"{WORK_DIR_NAME}/{path.name}",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=TIMEOUT_SECONDS,
            check=False,
            cwd=ESLINT_HOME,
        )
    finally:
        path.unlink(missing_ok=True)
    # ESLint exits 1 when it finds violations and 2 when it fails to run.
    if completed.returncode not in (0, 1):
        raise RuntimeError(f"ESLint failed on {file_name}: {completed.stderr.strip()[:2000]}")
    issues: list[Issue] = []
    seen: set[tuple[str, int]] = set()
    for result in json.loads(completed.stdout or "[]"):
        for message in result.get("messages", []):
            rule = message.get("ruleId")
            if rule is None:
                # A parse error or an ignored file. Rewrites are parsed before they get here,
                # so treat it as a failure rather than a clean result.
                raise RuntimeError(f"ESLint could not check {file_name}: {message['message']}")
            line = int(message.get("line") or 0) or None
            # ESLint's no-unused-vars and SonarJS's copy report the same thing.
            key = (rule.removeprefix("sonarjs/"), line or 0)
            if key in seen:
                continue
            seen.add(key)
            issues.append(
                Issue(
                    rule_id=f"eslint:{rule}",
                    message=message["message"],
                    source=LINTER_SOURCE,
                    line=line,
                    end_line=message.get("endLine"),
                )
            )
    return issues


def run_ruff(
    source: str,
    file_name: str,
    select: str = DEFAULT_RUFF_SELECT,
    options: Sequence[str] = DEFAULT_RUFF_OPTIONS,
) -> list[Issue]:
    command = [
        sys.executable,
        "-m",
        "ruff",
        "check",
        "--isolated",
        "--no-cache",
        "--output-format=json",
        f"--select={select}",
        "--exit-zero",
        f"--stdin-filename={Path(file_name).name}",
    ]
    for option in options:
        command += ["--config", option]
    try:
        completed = subprocess.run(
            [*command, "-"],
            input=source,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError as error:
        raise StaticCheckerUnavailableError(str(error)) from error
    if completed.returncode != 0:
        if "No module named ruff" in completed.stderr:
            raise StaticCheckerUnavailableError("ruff is not installed: pip install ruff")
        raise RuntimeError(f"ruff failed on {file_name}: {completed.stderr.strip()[:2000]}")
    return [
        Issue(
            rule_id=f"ruff:{item.get('code') or 'invalid-syntax'}",
            message=item["message"],
            source=LINTER_SOURCE,
            line=item["location"]["row"],
            end_line=item["end_location"]["row"],
        )
        for item in json.loads(completed.stdout or "[]")
    ]


def run_python_checks(source: str) -> list[Issue]:
    """Findings of the rule checker and the extra checks, under SonarQube's rule ids."""
    findings = [
        *(item for item in python_rule_checks.check_source(source) if item.rule in RULE_CHECKS),
        *python_extra_checks.check_source(source),
    ]
    descriptions = {**python_rule_checks.CHECK_DESCRIPTIONS, **python_extra_checks.DESCRIPTIONS}
    return [
        Issue(
            rule_id=item.rule,
            message=descriptions[item.rule],
            source=LINTER_SOURCE,
            line=item.line,
        )
        for item in sorted(set(findings))
    ]


def check_source(source: str, file_name: str, language: str) -> list[Issue]:
    """The checker's findings on ``source``, sorted by line."""
    if language == JAVASCRIPT:
        issues = run_eslint(source, file_name)
    elif language == PYTHON:
        issues = [*run_ruff(source, file_name), *run_python_checks(source)]
    else:
        raise ValueError(f"Unsupported language: {language}")
    return sorted(issues, key=lambda item: (item.line or 0, item.rule_id))


def ensure_available(languages: Sequence[str]) -> None:
    """Fail before a run starts, not on its first file."""
    probes = {PYTHON: ("x = 1\n", "probe.py"), JAVASCRIPT: ("export const x = 1;\n", "probe.js")}
    for language in set(languages):
        source, name = probes[language]
        check_source(source, name, language)
