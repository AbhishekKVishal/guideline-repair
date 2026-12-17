"""Check out each subject project's last dataset release, without installing or running it.

Enough for static analysis and SonarQube scans. Running the test suites additionally needs
scripts/prepare_subject_projects.py, which executes the projects' own code.
"""

from __future__ import annotations

from guideline_repair.data.subject_projects import checkout_last_release, load_subjects
from guideline_repair.evaluation.rq1_ranking_ladder import load_settings


def main() -> None:
    subjects = load_subjects()
    for name in load_settings()["subject_projects"]:
        print(f"{name}: {checkout_last_release(subjects[name])}", flush=True)


if __name__ == "__main__":
    main()
