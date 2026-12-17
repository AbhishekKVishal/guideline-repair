"""Clone each candidate at its last dataset release, install it, and run its tests.

Writes reports/results/subject_project_test_baselines.json, the evidence used to pick
the eight subject projects with runnable test suites.

Usage:
    python scripts/prepare_subject_projects.py click jinja
    python scripts/prepare_subject_projects.py            # all candidates
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from guideline_repair.data.subject_projects import (
    SubjectProject,
    build_environment,
    checkout_last_release,
    load_subjects,
    run_baseline_tests,
)
from guideline_repair.paths import RESULTS_DIR

OUTPUT_PATH = RESULTS_DIR / "subject_project_test_baselines.json"


def prepare(subject: SubjectProject) -> dict:
    started = time.monotonic()
    record: dict = {"name": subject.name}
    try:
        record["release"] = checkout_last_release(subject)
        build_environment(subject)
        result = run_baseline_tests(subject)
        record.update(
            passed=len(result.passed),
            failed=len(result.failed),
            pass_rate=round(result.pass_rate, 4),
            collection_error=result.collection_error,
            timed_out=result.timed_out,
            output_tail=result.output_tail[-600:],
        )
    except (subprocess.SubprocessError, KeyError, OSError) as error:
        record["setup_error"] = str(error)[:600]
    record["seconds"] = round(time.monotonic() - started, 1)
    print(json.dumps({k: v for k, v in record.items() if k != "output_tail"}), flush=True)
    return record


def main() -> None:
    subjects = load_subjects()
    names = sys.argv[1:] or list(subjects)
    existing = json.loads(OUTPUT_PATH.read_text(encoding="utf-8")) if OUTPUT_PATH.exists() else {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for record in pool.map(prepare, [subjects[name] for name in names]):
            existing[record["name"]] = record
            OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
            OUTPUT_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
