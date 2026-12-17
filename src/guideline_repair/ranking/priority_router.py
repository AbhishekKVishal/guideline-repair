"""Score live findings with the trained model; this is what orders the tool's worklist."""

from __future__ import annotations

import ast
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
import yaml

from guideline_repair.analysis.python_symbols import FunctionSpan, SymbolLocator
from guideline_repair.domain import Finding, RankedFinding
from guideline_repair.features.python_function_features import (
    compute_function_metrics,
    text_channels,
)
from guideline_repair.paths import CONFIG_DIR, MODELS_DIR
from guideline_repair.ranking.feature_models import NUMERIC_FEATURES

DEFAULT_MODEL_PATH = MODELS_DIR / "priority_ranker.joblib"
_UNMAPPED_RULE = "unmapped"


@lru_cache(maxsize=1)
def _crosswalk() -> dict:
    path = CONFIG_DIR / "analyser_to_sonarqube_rules.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def canonical_rule(finding: Finding) -> str:
    """The SonarQube rule a finding corresponds to, or a marker the encoder treats as unknown."""
    if finding.tool == "sonarqube":
        return finding.rule_id
    return _crosswalk().get(finding.tool, {}).get(finding.rule_id, _UNMAPPED_RULE)


def _issue_type(finding: Finding) -> str:
    return _crosswalk()["default_issue_type"].get(finding.tool, "CODE_SMELL")


def _empty_features() -> dict:
    return {**dict.fromkeys(NUMERIC_FEATURES, 0.0), "identifier_text": "", "comment_text": ""}


def _function_features(span: FunctionSpan, lines: list[str], method_names: set[str]) -> dict:
    source = "\n".join(lines[span.start_line - 1 : span.end_line])
    metrics = compute_function_metrics(span.node, source, span.node.name in method_names)
    identifiers, comments = text_channels(span.node, source)
    return {**metrics.to_dict(), "identifier_text": identifiers, "comment_text": comments}


def findings_to_records(path: Path, findings: Sequence[Finding]) -> pd.DataFrame:
    """Build the feature frame the model expects, from a file on disk."""
    source = path.read_text(encoding="utf-8", errors="replace")
    lines = source.splitlines()
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        tree = None
    locator = SymbolLocator(tree) if tree else None
    method_names: set[str] = set()
    if tree:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                method_names.update(
                    item.name
                    for item in node.body
                    if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
                )
    function_count = len(locator.spans) if locator else 0

    rows = []
    for finding in findings:
        span = locator.span_at(finding.line) if locator else None
        features = (
            _function_features(span, lines, method_names) if span is not None else _empty_features()
        )
        rows.append(
            {
                **features,
                "file_line_count": len(lines),
                "file_function_count": function_count,
                "rule": canonical_rule(finding),
                "severity": finding.severity,
                "issue_type": _issue_type(finding),
            }
        )
    return pd.DataFrame(rows)


class PriorityRouter:
    """Rank findings by the predicted probability that a developer would act on them."""

    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH) -> None:
        if not model_path.exists():
            raise FileNotFoundError(
                f"No trained model at {model_path}. Run: python scripts/run_rq1_ranking_ladder.py"
            )
        self.model = joblib.load(model_path)

    def rank(self, path: Path, findings: Sequence[Finding]) -> list[RankedFinding]:
        if not findings:
            return []
        if path.suffix != ".py":
            # The model was trained on Python history, so JavaScript keeps its analyser order.
            return [RankedFinding(item, 1.0) for item in findings]
        records = findings_to_records(path, findings)
        scores = self.model.predict_proba(records)[:, 1]
        ranked = [
            RankedFinding(item, float(score)) for item, score in zip(findings, scores, strict=True)
        ]
        return sorted(ranked, key=lambda item: -item.priority)
