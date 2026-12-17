"""Measure advisory-mode grounding over files from the subject projects' production code.

Usage:
    python scripts/run_advisory_grounding.py --files-per-project 5
"""

from __future__ import annotations

import argparse
import json

from guideline_repair.data.subject_projects import load_subjects
from guideline_repair.evaluation.advisory_grounding import measure_grounding, select_files
from guideline_repair.evaluation.rq1_ranking_ladder import load_settings
from guideline_repair.llm.gemini_model import build_gemini_model


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files-per-project", type=int, default=5)
    arguments = parser.parse_args()
    settings = load_settings()
    subjects = load_subjects()
    files = []
    for name in settings["subject_projects"]:
        subject = subjects[name]
        candidates = []
        for root in subject.source_roots:
            location = subject.source_dir / root
            candidates += sorted(location.rglob("*.py")) if location.is_dir() else [location]
        files += select_files(
            [path for path in candidates if path.exists()],
            arguments.files_per_project,
            settings["random_seed"],
        )
    result = measure_grounding(files, build_gemini_model())
    print(json.dumps({key: value for key, value in result.items() if key != "details"}, indent=2))


if __name__ == "__main__":
    main()
