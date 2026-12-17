"""Run RQ3 and RQ4: all configurations, three runs each, measured by SonarQube.

Needs a Gemini API key, the SonarQube server, and prepared subject projects. Finished runs and
model calls are kept, so the command can be repeated after a quota stop.

Usage:
    python scripts/run_rq3_repair_evaluation.py
    python scripts/run_rq3_repair_evaluation.py --projects click jinja --no-tests
"""

from __future__ import annotations

import argparse

from guideline_repair.data.subject_projects import load_subjects
from guideline_repair.evaluation.rq1_ranking_ladder import load_settings
from guideline_repair.evaluation.rq3_repair_experiment import (
    OUTPUT_DIR,
    load_results,
    run_project,
    summarise_rq3,
)
from guideline_repair.evaluation.sonarqube_service import SonarQubeClient, start_server
from guideline_repair.llm.gemini_model import build_gemini_model
from guideline_repair.ranking.priority_router import PriorityRouter


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects", nargs="*")
    parser.add_argument(
        "--no-tests",
        action="store_true",
        help="Skip test suites. Behaviour preservation is then unmeasured; report it that way.",
    )
    arguments = parser.parse_args()

    settings = load_settings()
    subjects = load_subjects()
    names = arguments.projects or settings["subject_projects"]
    start_server()
    client = SonarQubeClient()
    model = build_gemini_model()
    router = PriorityRouter()

    for name in names:
        run_project(
            subjects[name],
            model,
            router.rank,
            client,
            settings["rq3"]["files_per_project"],
            settings["rq3"]["runs_per_configuration"],
            settings["random_seed"],
            settings["rq3"]["routed_fraction"],
            run_tests=not arguments.no_tests,
        )

    tables = summarise_rq3(load_results())
    for table_name, table in tables.items():
        table.to_csv(OUTPUT_DIR / f"{table_name}.csv")
        print(f"\n{table_name}\n{table.to_string()}")
    environment = client.environment()
    (OUTPUT_DIR / "sonarqube_environment.txt").write_text(
        f"version={environment.sonarqube_version}\npython_profile={environment.python_profile}\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
