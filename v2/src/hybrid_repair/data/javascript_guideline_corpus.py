"""JavaScript examples: synthetic functions to train on, real functions to test on.

The synthetic functions are v1's LLM-generated violating/compliant pairs that ESLint
confirmed, so every label is checked by the analyser rather than taken from the LLM. Each
function is linted for all rules, not just the one it was written for. The real functions
come from repositories never trained on, and measure how well synthetic training transfers.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from guideline_repair.data.javascript_corpus import (
    CORPUS_PATH,
    load_rule_config,
    sample_evaluation_set,
)
from guideline_repair.evaluation.rq2_synthetic_transfer import (
    SYNTHETIC_PAIRS_PATH,
    label_synthetic_functions,
)

from hybrid_repair.analysis.code_units import JAVASCRIPT

RULE_PREFIX = "eslint:"


def javascript_rule_ids() -> list[str]:
    return [item["id"] for item in load_rule_config()["rules"]]


def _with_rule_lists(frame: pd.DataFrame, rule_ids: list[str]) -> pd.Series:
    return frame[rule_ids].apply(
        lambda row: sorted(f"{RULE_PREFIX}{rule}" for rule in rule_ids if row[rule] == 1),
        axis=1,
    )


def build_synthetic_rows(settings: dict) -> pd.DataFrame:
    """Labelled synthetic functions, or an empty frame before they have been generated."""
    if not SYNTHETIC_PAIRS_PATH.exists():
        return pd.DataFrame()
    rule_ids = javascript_rule_ids()
    frame = label_synthetic_functions(SYNTHETIC_PAIRS_PATH, rule_ids)
    generator = np.random.default_rng(settings["random_seed"])
    validation = generator.random(len(frame)) < settings["javascript_corpus"]["validation_fraction"]
    return pd.DataFrame(
        {
            "language": JAVASCRIPT,
            "origin": "synthetic",
            "project": "synthetic",
            "release": "",
            "file_path": frame["file_path"],
            "function": frame["function_name"],
            "start_line": frame["start_line"],
            "source": frame["source"],
            "rules": _with_rule_lists(frame, rule_ids),
            "split": np.where(validation, "validation", "train"),
        }
    )


def build_real_test_rows(settings: dict) -> pd.DataFrame:
    """Held-out real functions, labelled by ESLint, from repositories never trained on."""
    if not CORPUS_PATH.exists():
        return pd.DataFrame()
    rule_ids = javascript_rule_ids()
    corpus = pd.read_parquet(CORPUS_PATH)
    test = sample_evaluation_set(
        corpus, rule_ids, settings["javascript_corpus"]["real_test_functions"], settings["random_seed"]
    )
    return pd.DataFrame(
        {
            "language": JAVASCRIPT,
            "origin": "real",
            "project": test["repository"],
            "release": "",
            "file_path": test["file_path"],
            "function": test["function_name"],
            "start_line": test["start_line"],
            "source": test["source"],
            "rules": _with_rule_lists(test, rule_ids),
            "split": "test",
        }
    )
