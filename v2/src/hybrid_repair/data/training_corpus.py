"""Combine Python guideline data, synthetic Python and synthetic JavaScript into one corpus.

``rules`` is the label the detector trains on. For Python dataset functions it is the
cleaned label (recorded issues plus trusted checker findings, see ``label_cleaning``);
``dataset_rules`` keeps the issues the dataset recorded, so scores can also be reported
against SonarQube's own findings.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from hybrid_repair.data.javascript_guideline_corpus import (
    build_real_test_rows,
    build_synthetic_rows,
)
from hybrid_repair.data.label_cleaning import apply_label_policy
from hybrid_repair.data.python_guideline_corpus import build_python_corpus, source_hash
from hybrid_repair.data.synthetic_python import build_synthetic_python_rows, read_pairs
from hybrid_repair.paths import LABEL_REPORTS_DIR, SYNTHETIC_PYTHON_PATH, TRAINING_CORPUS_PATH

COLUMNS = [
    "language",
    "origin",
    "project",
    "release",
    "file_path",
    "function",
    "start_line",
    "source",
    "rules",
    "dataset_rules",
    "split",
]
AGREEMENT_REPORT = LABEL_REPORTS_DIR / "checker_agreement.csv"


def build_training_corpus(settings: dict, path: Path = TRAINING_CORPUS_PATH) -> pd.DataFrame:
    python, agreement, trusted = apply_label_policy(build_python_corpus(settings), settings)
    LABEL_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    agreement.to_csv(AGREEMENT_REPORT, index=False)

    corpus_settings = settings["python_corpus"]
    synthetic_python = build_synthetic_python_rows(
        read_pairs(SYNTHETIC_PYTHON_PATH),
        trusted,
        set(python["source"].map(source_hash)),
        corpus_settings["min_function_lines"],
        corpus_settings["max_function_lines"],
    )
    javascript = [build_synthetic_rows(settings), build_real_test_rows(settings)]
    javascript = [part.assign(dataset_rules=part["rules"]) for part in javascript if len(part)]

    parts = [python, synthetic_python, *javascript]
    corpus = pd.concat([part[COLUMNS] for part in parts if len(part)], ignore_index=True)
    for column in ("rules", "dataset_rules"):
        corpus[column] = corpus[column].map(list)
    path.parent.mkdir(parents=True, exist_ok=True)
    corpus.to_parquet(path)
    return corpus


def load_training_corpus(path: Path = TRAINING_CORPUS_PATH) -> pd.DataFrame:
    corpus = pd.read_parquet(path)
    corpus["rules"] = corpus["rules"].map(list)
    if "dataset_rules" in corpus:
        corpus["dataset_rules"] = corpus["dataset_rules"].map(list)
    else:  # a corpus built before label cleaning existed
        corpus["dataset_rules"] = corpus["rules"]
    return corpus


def corpus_summary(corpus: pd.DataFrame) -> pd.DataFrame:
    """Functions and functions-with-any-issue per language, origin and split."""
    return (
        corpus.assign(
            with_issues=corpus["rules"].map(bool),
            with_recorded_issues=corpus["dataset_rules"].map(bool),
        )
        .groupby(["language", "origin", "split"])
        .agg(
            functions=("source", "size"),
            with_issues=("with_issues", "sum"),
            with_recorded_issues=("with_recorded_issues", "sum"),
        )
        .reset_index()
    )
