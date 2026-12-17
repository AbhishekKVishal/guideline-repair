"""Baselines and feature-based models: the lower rungs of the RQ1 ladder."""

from __future__ import annotations

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

NUMERIC_FEATURES = [
    "lines_of_code",
    "parameter_count",
    "max_nesting_depth",
    "cognitive_complexity",
    "comment_ratio",
    "return_count",
    "call_count",
    "has_docstring",
    "is_method",
    "is_private",
    "is_async",
    "file_line_count",
    "file_function_count",
]
CATEGORICAL_FEATURES = ["rule", "severity", "issue_type"]
TEXT_FEATURES = ["identifier_text", "comment_text"]
SEVERITY_ORDER = {"INFO": 0, "MINOR": 1, "MAJOR": 2, "CRITICAL": 3, "BLOCKER": 4}


def _text_vectoriser(max_features: int) -> TfidfVectorizer:
    return TfidfVectorizer(
        max_features=max_features,
        ngram_range=(1, 2),
        min_df=3,
        sublinear_tf=True,
        token_pattern=r"(?u)\b\w\w+\b",
    )


def _feature_transformer(max_text_features: int) -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("numeric", StandardScaler(), NUMERIC_FEATURES),
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore", min_frequency=5),
                CATEGORICAL_FEATURES,
            ),
            ("identifiers", _text_vectoriser(max_text_features), "identifier_text"),
            # Comments are a separate channel, so their vocabulary has its own weights.
            ("comments", _text_vectoriser(max_text_features // 4), "comment_text"),
        ]
    )


def make_linear_model(regularisation_c: float = 1.0, max_text_features: int = 20_000) -> Pipeline:
    return Pipeline(
        [
            ("features", _feature_transformer(max_text_features)),
            (
                "classifier",
                LogisticRegression(
                    C=regularisation_c, class_weight="balanced", max_iter=2000, solver="liblinear"
                ),
            ),
        ]
    )


def make_boosting_model(seed: int = 0, max_text_features: int = 20_000) -> Pipeline:
    return Pipeline(
        [
            ("features", _feature_transformer(max_text_features)),
            (
                "classifier",
                LGBMClassifier(
                    n_estimators=400,
                    learning_rate=0.05,
                    num_leaves=31,
                    min_child_samples=10,
                    subsample=0.8,
                    subsample_freq=1,
                    colsample_bytree=0.3,
                    reg_lambda=1.0,
                    class_weight="balanced",
                    random_state=seed,
                    verbose=-1,
                    n_jobs=-1,
                ),
            ),
        ]
    )


class _GroupRateClassifier(ClassifierMixin, BaseEstimator):
    """Predict the training-set action rate of a finding's category."""

    column: str = ""

    def fit(self, records: pd.DataFrame, labels: np.ndarray) -> _GroupRateClassifier:
        labels = np.asarray(labels)
        self.classes_ = np.array([0, 1])
        self.global_rate_ = float(labels.mean())
        frame = pd.DataFrame({"key": records[self.column].to_numpy(), "label": labels})
        self.rates_ = frame.groupby("key")["label"].mean().to_dict()
        return self

    def predict_proba(self, records: pd.DataFrame) -> np.ndarray:
        positive = (
            records[self.column].map(self.rates_).fillna(self.global_rate_).to_numpy(dtype=float)
        )
        return np.column_stack([1 - positive, positive])

    def predict(self, records: pd.DataFrame) -> np.ndarray:
        # Compare with the base rate, so the imbalance does not make it always say one class.
        return (self.predict_proba(records)[:, 1] >= self.global_rate_).astype(int)


class SeverityBaseline(_GroupRateClassifier):
    """What linters offer today: a fixed ranking by severity."""

    column = "severity"


class RulePriorBaseline(_GroupRateClassifier):
    """A learned rule-level prior, with no information about the code itself.

    If the full models cannot beat this, then function and project context add nothing.
    """

    column = "rule"
