"""Choose each rule's threshold on validation data, and score a detector per rule."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score

from hybrid_repair.detection.rule_detector import RuleDetectorBase, rule_language

CANDIDATE_THRESHOLDS = np.round(np.arange(0.05, 0.96, 0.05), 2)


def tune_thresholds(
    probabilities: np.ndarray,
    labels: np.ndarray,
    languages: Sequence[str],
    rules: Sequence[str],
    default: float,
    min_positives: int,
) -> dict[str, float]:
    """Per rule, the threshold with the best validation F1; the default if too few positives."""
    languages = np.asarray(languages)
    thresholds: dict[str, float] = {}
    for column, rule in enumerate(rules):
        rows = languages == rule_language(rule)
        truth = labels[rows, column]
        if truth.sum() < min_positives:
            thresholds[rule] = default
            continue
        scores = probabilities[rows, column]
        best = max(
            CANDIDATE_THRESHOLDS,
            key=lambda value: (f1_score(truth, scores >= value, zero_division=0), value),
        )
        thresholds[rule] = float(best)
    return thresholds


def per_rule_scores(
    detector: RuleDetectorBase,
    frame: pd.DataFrame,
    labels: np.ndarray,
    min_support: int = 1,
) -> pd.DataFrame:
    """Precision, recall and F1 per rule on ``frame``, counting only same-language functions."""
    predicted = detector.predict(frame["source"].tolist(), frame["language"].tolist())
    languages = frame["language"].to_numpy()
    rows = []
    for column, rule in enumerate(detector.rules):
        selected = languages == rule_language(rule)
        truth = labels[selected, column]
        if truth.sum() < min_support:
            continue
        guess = predicted[selected, column]
        rows.append(
            {
                "rule": rule,
                "language": rule_language(rule),
                "support": int(truth.sum()),
                "predicted": int(guess.sum()),
                "threshold": detector.thresholds[rule],
                "precision": float(precision_score(truth, guess, zero_division=0)),
                "recall": float(recall_score(truth, guess, zero_division=0)),
                "f1": float(f1_score(truth, guess, zero_division=0)),
            }
        )
    return pd.DataFrame(rows)


def summarise_scores(scores: pd.DataFrame, label: str) -> dict:
    if scores.empty:
        return {"set": label, "rules_scored": 0}
    weights = scores["support"] / scores["support"].sum()
    return {
        "set": label,
        "rules_scored": len(scores),
        "macro_precision": float(scores["precision"].mean()),
        "macro_recall": float(scores["recall"].mean()),
        "macro_f1": float(scores["f1"].mean()),
        "support_weighted_f1": float((scores["f1"] * weights).sum()),
    }
