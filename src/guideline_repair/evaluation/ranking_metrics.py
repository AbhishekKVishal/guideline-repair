"""Classification and ranking metrics for RQ1."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)

MINIMUM_RULE_SUPPORT = 20


def precision_at_fraction(labels: np.ndarray, scores: np.ndarray, fraction: float) -> float:
    """Precision among the top-scored fraction: what a developer reading a worklist sees."""
    count = max(1, int(round(len(labels) * fraction)))
    # Ties broken by position would favour whichever class is listed first.
    generator = np.random.default_rng(0)
    order = np.lexsort((generator.random(len(scores)), -scores))
    return float(labels[order[:count]].mean())


def overall_metrics(labels: np.ndarray, scores: np.ndarray, predictions: np.ndarray) -> dict:
    labels = np.asarray(labels)
    scores = np.asarray(scores)
    predictions = np.asarray(predictions)
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, predictions, average="binary", zero_division=0
    )
    has_both_classes = len(np.unique(labels)) == 2
    return {
        "records": int(len(labels)),
        "positive_rate": float(labels.mean()),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "class_macro_f1": float(f1_score(labels, predictions, average="macro", zero_division=0)),
        "accuracy": float((labels == predictions).mean()),
        "auroc": float(roc_auc_score(labels, scores)) if has_both_classes else float("nan"),
        "average_precision": (
            float(average_precision_score(labels, scores)) if has_both_classes else float("nan")
        ),
        "precision_at_20pct": precision_at_fraction(labels, scores, 0.2),
    }


def per_rule_metrics(
    frame: pd.DataFrame, minimum_support: int = MINIMUM_RULE_SUPPORT
) -> pd.DataFrame:
    """Precision, recall and F1 per rule, for rules with enough evidence to measure."""
    rows = []
    for rule, group in frame.groupby("rule"):
        if len(group) < minimum_support:
            continue
        precision, recall, f1, _ = precision_recall_fscore_support(
            group["label"], group["prediction"], average="binary", zero_division=0
        )
        rows.append(
            {
                "rule": rule,
                "support": len(group),
                "positive_rate": float(group["label"].mean()),
                "precision": float(precision),
                "recall": float(recall),
                "f1": float(f1),
            }
        )
    return pd.DataFrame(rows)


def rule_macro_f1(frame: pd.DataFrame, minimum_support: int = MINIMUM_RULE_SUPPORT) -> float:
    """Macro-F1 across rules, as the proposal specifies; frequent rules cannot dominate it."""
    table = per_rule_metrics(frame, minimum_support)
    return float(table["f1"].mean()) if len(table) else float("nan")
