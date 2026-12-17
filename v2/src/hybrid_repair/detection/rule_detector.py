"""Multi-label rule detectors: given a function's source, which guideline rules does it break?

Two models share one interface. ``TfidfRuleDetector`` is a per-rule logistic regression over
code tokens and structural counts; it trains in minutes on a CPU. ``TransformerRuleDetector``
(in ``transformer_detector``) fine-tunes a pretrained code encoder. Each rule belongs to one
language, is trained only on that language's functions, and is never reported for the other.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
from joblib import Parallel, delayed
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from hybrid_repair.analysis.code_units import JAVASCRIPT, PYTHON, CodeUnit
from hybrid_repair.detection.code_text import (
    STRUCTURAL_FEATURE_NAMES,
    code_tokens,
    structural_features,
)

METADATA_FILE = "detector.json"
TFIDF_FILE = "tfidf_detector.joblib"


def rule_language(rule_id: str) -> str:
    """``python:S117`` is a Python rule; ``eslint:no-var`` a JavaScript one."""
    if rule_id.startswith("python:"):
        return PYTHON
    if rule_id.startswith(("eslint:", "javascript:")):
        return JAVASCRIPT
    raise ValueError(f"Cannot tell the language of rule {rule_id}")


def label_matrix(rule_lists: Sequence[Sequence[str]], rules: Sequence[str]) -> np.ndarray:
    index = {rule: position for position, rule in enumerate(rules)}
    matrix = np.zeros((len(rule_lists), len(rules)), dtype=np.int8)
    for row, items in enumerate(rule_lists):
        for rule in items:
            if rule in index:
                matrix[row, index[rule]] = 1
    return matrix


def language_mask(languages: Sequence[str], rules: Sequence[str]) -> np.ndarray:
    """1 where a rule applies to the function's language."""
    rule_languages = np.array([rule_language(rule) for rule in rules])
    return (np.asarray(languages)[:, None] == rule_languages[None, :]).astype(np.int8)


def _fit_rule(
    features: sparse.csr_matrix,
    rows: np.ndarray,
    labels: np.ndarray,
    regularisation_c: float,
    seed: int,
) -> LogisticRegression | None:
    """One rule's classifier, trained on functions of the rule's language only."""
    target = labels[rows]
    if target.sum() == 0 or target.sum() == len(target):
        return None
    model = LogisticRegression(
        C=regularisation_c,
        class_weight="balanced",
        solver="liblinear",
        max_iter=2000,
        random_state=seed,
    )
    return model.fit(features[rows], target)


@dataclass(frozen=True)
class Detection:
    unit: CodeUnit
    rule_id: str
    probability: float


class RuleDetectorBase:
    """Shared prediction, thresholding and persistence for both detector kinds."""

    kind = "base"

    def __init__(self, rules: Sequence[str], default_threshold: float = 0.5) -> None:
        self.rules = list(rules)
        self.thresholds = dict.fromkeys(self.rules, default_threshold)

    def predict_proba(self, sources: Sequence[str], languages: Sequence[str]) -> np.ndarray:
        raise NotImplementedError

    def threshold_vector(self) -> np.ndarray:
        return np.array([self.thresholds[rule] for rule in self.rules])

    def predict(self, sources: Sequence[str], languages: Sequence[str]) -> np.ndarray:
        return (self.predict_proba(sources, languages) >= self.threshold_vector()).astype(np.int8)

    def detect(self, units: Sequence[CodeUnit], language: str) -> list[Detection]:
        """Rules predicted for each unit, most confident first."""
        if not units:
            return []
        probabilities = self.predict_proba([unit.source for unit in units], [language] * len(units))
        thresholds = self.threshold_vector()
        found = [
            Detection(unit, rule, float(probabilities[row, column]))
            for row, unit in enumerate(units)
            for column, rule in enumerate(self.rules)
            if probabilities[row, column] >= thresholds[column]
        ]
        return sorted(found, key=lambda item: item.probability, reverse=True)

    def _metadata(self) -> dict:
        return {"kind": self.kind, "rules": self.rules, "thresholds": self.thresholds}


class TfidfRuleDetector(RuleDetectorBase):
    kind = "tfidf"

    def __init__(
        self,
        rules: Sequence[str],
        max_features: int = 60_000,
        ngram_max: int = 2,
        regularisation_c: float = 0.5,
        default_threshold: float = 0.5,
        seed: int = 0,
    ) -> None:
        super().__init__(rules, default_threshold)
        self.regularisation_c = regularisation_c
        self.seed = seed
        self.vectoriser = TfidfVectorizer(
            tokenizer=str.split,
            preprocessor=None,
            lowercase=False,
            token_pattern=None,
            ngram_range=(1, ngram_max),
            max_features=max_features,
            min_df=2,
            sublinear_tf=True,
            dtype=np.float32,
        )
        self.scaler = StandardScaler()
        self.classifiers: dict[str, LogisticRegression] = {}

    def _features(
        self, sources: Sequence[str], languages: Sequence[str], fit: bool = False
    ) -> sparse.csr_matrix:
        texts = [
            code_tokens(source, language)
            for source, language in zip(sources, languages, strict=True)
        ]
        counts = np.log1p(
            np.array(
                [
                    [
                        structural_features(source, language)[name]
                        for name in STRUCTURAL_FEATURE_NAMES
                    ]
                    for source, language in zip(sources, languages, strict=True)
                ],
                dtype=np.float32,
            )
        )
        if fit:
            text_matrix = self.vectoriser.fit_transform(texts)
            count_matrix = self.scaler.fit_transform(counts)
        else:
            text_matrix = self.vectoriser.transform(texts)
            count_matrix = self.scaler.transform(counts)
        return sparse.hstack([text_matrix, sparse.csr_matrix(count_matrix)], format="csr")

    def fit(
        self, sources: Sequence[str], languages: Sequence[str], labels: np.ndarray
    ) -> TfidfRuleDetector:
        features = self._features(sources, languages, fit=True)
        mask = language_mask(languages, self.rules)
        fitted = Parallel(n_jobs=-1)(
            delayed(_fit_rule)(
                features, mask[:, column] == 1, labels[:, column], self.regularisation_c, self.seed
            )
            for column in range(len(self.rules))
        )
        self.classifiers = {
            rule: model for rule, model in zip(self.rules, fitted, strict=True) if model is not None
        }
        return self

    def predict_proba(self, sources: Sequence[str], languages: Sequence[str]) -> np.ndarray:
        features = self._features(sources, languages)
        mask = language_mask(languages, self.rules)
        probabilities = np.zeros((len(sources), len(self.rules)), dtype=np.float32)
        for column, rule in enumerate(self.rules):
            model = self.classifiers.get(rule)
            if model is not None:
                probabilities[:, column] = model.predict_proba(features)[:, 1]
        return probabilities * mask

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, directory / TFIDF_FILE)
        (directory / METADATA_FILE).write_text(
            json.dumps(self._metadata(), indent=2), encoding="utf-8"
        )


def load_detector(directory: Path) -> RuleDetectorBase:
    """Load whichever detector kind was saved in ``directory``, with its tuned thresholds."""
    metadata_path = directory / METADATA_FILE
    if not metadata_path.exists():
        raise FileNotFoundError(
            f"No trained detector in {directory}; run v2/scripts/train_rule_detector.py"
        )
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata["kind"] == "tfidf":
        detector: RuleDetectorBase = joblib.load(directory / TFIDF_FILE)
    elif metadata["kind"] == "transformer":
        from hybrid_repair.detection.transformer_detector import TransformerRuleDetector

        detector = TransformerRuleDetector.load(directory)
    else:
        raise ValueError(f"Unknown detector kind {metadata['kind']}")
    detector.thresholds = {rule: float(value) for rule, value in metadata["thresholds"].items()}
    return detector
