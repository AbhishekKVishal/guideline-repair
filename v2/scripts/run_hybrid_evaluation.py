"""Measure the hybrid repair with SonarQube: scan, fix, scan again, compare.

The project is copied first, so the original stays untouched as the "before" state and
the run can be repeated. Needs a Gemini API key and a trained detector.

Usage:
    python v2/scripts/run_hybrid_evaluation.py                       # dummy_project
    python v2/scripts/run_hybrid_evaluation.py --project path\\to\\project --test-command "..."
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from hybrid_repair.evaluation.sonar_comparison import (
    compare_snapshots,
    scan_project,
    write_comparison_report,
    write_snapshot_report,
)
from hybrid_repair.paths import DUMMY_PROJECT_DIR, REPORTS_DIR, WORKSPACE_DIR
from hybrid_repair.repair.project_fixer import fix_project
from hybrid_repair.runtime import build_checker, build_llm, load_deployed_detector, run_options
from hybrid_repair.settings import load_settings

DUMMY_TEST_COMMAND = (
    f'"{sys.executable}" -m pytest -q -p no:cacheprovider && node --test tests/web.test.js'
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=DUMMY_PROJECT_DIR)
    parser.add_argument("--test-command", default=None)
    parser.add_argument("--no-model", action="store_true", help="LLM review only, no detector")
    parser.add_argument(
        "--no-checker", action="store_true", help="no static checker or re-check rounds"
    )
    arguments = parser.parse_args()

    project = arguments.project.resolve()
    test_command = arguments.test_command or (
        DUMMY_TEST_COMMAND if project == DUMMY_PROJECT_DIR.resolve() else None
    )
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = REPORTS_DIR / "evaluations" / f"{project.name}-{stamp}"
    work = WORKSPACE_DIR / f"{project.name}-{stamp}"
    shutil.copytree(
        project, work, ignore=shutil.ignore_patterns(".scannerwork", "__pycache__", ".pytest_cache")
    )
    exclusions = load_settings()["evaluation"]["sonar_exclusions"]

    # Fail on a missing API key before spending a scan.
    llm = build_llm()
    detector = None if arguments.no_model else load_deployed_detector()
    checker = build_checker(False if arguments.no_checker else None)

    print("Scanning before the fix...", flush=True)
    before = scan_project(work, f"{project.name}-before", "before", exclusions)
    write_snapshot_report(before, run_dir)

    print("Fixing files...", flush=True)
    run = fix_project(
        work, detector, llm, run_options(test_command), run_dir / "fix", checker=checker
    )

    print("Scanning after the fix...", flush=True)
    after = scan_project(work, f"{project.name}-after", "after", exclusions)
    write_snapshot_report(after, run_dir)

    comparison = compare_snapshots(before, after)
    report = write_comparison_report(before, after, comparison, run_dir, run.to_dict())
    print(json.dumps({key: comparison[key] for key in list(comparison)[:5]}, indent=2))
    print(f"Report: {report}\nFixed copy: {work}")


if __name__ == "__main__":
    main()
