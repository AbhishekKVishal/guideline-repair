"""Canonical filesystem locations, all resolved relative to the project root."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(
    os.environ.get("GUIDELINE_REPAIR_ROOT", Path(__file__).resolve().parents[2])
).resolve()

CONFIG_DIR = PROJECT_ROOT / "configs"
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
INTERIM_DATA_DIR = DATA_DIR / "interim"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
MODELS_DIR = PROJECT_ROOT / "models"
REPORTS_DIR = PROJECT_ROOT / "reports"
RESULTS_DIR = REPORTS_DIR / "results"
FIGURES_DIR = REPORTS_DIR / "figures"
TOOLS_DIR = PROJECT_ROOT / ".tools"
WORKSPACE_DIR = PROJECT_ROOT / "workspace"
SUBJECT_REPOS_DIR = WORKSPACE_DIR / "subjects"
CREDENTIALS_DIR = PROJECT_ROOT / ".credentials"

DATASET_DUMP = RAW_DATA_DIR / "python_software_quality_dataset.dump"
PG_RESTORE = TOOLS_DIR / "pgsql" / "bin" / "pg_restore.exe"
