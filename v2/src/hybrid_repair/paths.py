"""Filesystem locations for version 2, resolved relative to the v2/ folder."""

from __future__ import annotations

import os
from pathlib import Path

V2_ROOT = Path(os.environ.get("HYBRID_REPAIR_ROOT", Path(__file__).resolve().parents[2])).resolve()
REPOSITORY_ROOT = V2_ROOT.parent

CONFIG_DIR = V2_ROOT / "configs"
CONFIG_PATH = CONFIG_DIR / "hybrid_repair.yaml"
DATA_DIR = V2_ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"
LLM_CACHE_DIR = DATA_DIR / "llm_cache"
MODELS_DIR = V2_ROOT / "models"
REPORTS_DIR = V2_ROOT / "reports"
WORKSPACE_DIR = V2_ROOT / "workspace"

TRAINING_CORPUS_PATH = PROCESSED_DIR / "guideline_training_corpus.parquet"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
SYNTHETIC_PYTHON_PATH = SYNTHETIC_DIR / "python_guideline_pairs.jsonl"
LABEL_REPORTS_DIR = REPORTS_DIR / "labels"
SYNTHETIC_REPORTS_DIR = REPORTS_DIR / "synthetic"
DETECTOR_DIR = MODELS_DIR / "rule_detector"
DETECTOR_REPORTS_DIR = REPORTS_DIR / "detector"
SONAR_REPORTS_DIR = REPORTS_DIR / "sonarqube"

DUMMY_PROJECT_DIR = REPOSITORY_ROOT / "dummy_project"
