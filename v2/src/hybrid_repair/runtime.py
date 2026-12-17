"""Build the detector, LLM client and run options from the settings file."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from hybrid_repair.analysis.static_checker import Checker, check_source, ensure_available
from hybrid_repair.detection.rule_detector import RuleDetectorBase, load_detector
from hybrid_repair.llm.gemini_file_client import GeminiFileClient
from hybrid_repair.paths import DETECTOR_DIR, REPORTS_DIR
from hybrid_repair.repair.project_fixer import RunOptions
from hybrid_repair.settings import load_settings


def detector_directory(kind: str) -> Path:
    return DETECTOR_DIR / kind


def load_deployed_detector(kind: str | None = None) -> RuleDetectorBase:
    return load_detector(detector_directory(kind or load_settings()["detector"]["deployed"]))


def build_llm() -> GeminiFileClient:
    repair = load_settings()["repair"]
    return GeminiFileClient(
        repair["model"],
        temperature=repair["temperature"],
        requests_per_minute=repair["requests_per_minute"],
    )


def run_options(test_command: str | None = None, advisory: bool = False) -> RunOptions:
    repair = load_settings()["repair"]
    return RunOptions(
        languages=dict(repair["languages"]),
        excluded_directories=list(repair["excluded_directories"]),
        max_attempts=repair["max_attempts"],
        max_file_lines=repair["max_file_lines"],
        test_command=test_command,
        advisory=advisory,
        max_rounds=repair.get("max_rounds", 1),
        update_callers=repair.get("update_callers", True),
        test_directories=list(repair.get("test_directories", ["tests", "test"])),
    )


def build_checker(enabled: bool | None = None) -> Checker | None:
    """The static checker, or None when switched off. Fails now if a tool is missing."""
    repair = load_settings()["repair"]
    if not (repair.get("static_checker", False) if enabled is None else enabled):
        return None
    ensure_available(set(repair["languages"].values()))
    return check_source


def new_report_dir(project: Path, kind: str = "fix_runs") -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return REPORTS_DIR / kind / f"{project.resolve().name}-{stamp}"
