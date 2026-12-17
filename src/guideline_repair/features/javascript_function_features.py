"""Features for JavaScript functions, mirroring the Python channels for RQ2."""

from __future__ import annotations

import re

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from guideline_repair.analysis.javascript_syntax import parse_javascript, walk
from guideline_repair.features.identifier_tokens import identifier_document, identifiers_in

# Operators and keywords carry much of the signal for these rules (var, ==, ?:).
CODE_TOKEN_PATTERN = r"[A-Za-z_$][\w$]*|===?|!==?|=>|\?|:|\{|\}|\(|\)|;|\+\+|--|&&|\|\|"
_NESTING_NODES = {
    "if_statement",
    "for_statement",
    "for_in_statement",
    "while_statement",
    "do_statement",
    "switch_statement",
    "try_statement",
}
_BRANCH_NODES = _NESTING_NODES | {"ternary_expression", "catch_clause", "binary_expression"}
NUMERIC_COLUMNS = [
    "lines_of_code",
    "parameter_count",
    "max_nesting_depth",
    "branch_count",
    "string_count",
]
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)


def function_metrics(source: str) -> dict[str, float]:
    root = parse_javascript(source)
    parameter_count = 0
    branch_count = 0
    string_count = 0
    for node in walk(root):
        if node.type == "formal_parameters":
            parameter_count = max(parameter_count, node.named_child_count)
        elif node.type in _BRANCH_NODES:
            branch_count += 1
        elif node.type == "string":
            string_count += 1

    def depth(node, current: int = 0) -> int:
        here = current + (node.type in _NESTING_NODES)
        return max([here, *(depth(child, here) for child in node.children)])

    return {
        "lines_of_code": float(sum(1 for line in source.splitlines() if line.strip())),
        "parameter_count": float(parameter_count),
        "max_nesting_depth": float(depth(root)),
        "branch_count": float(branch_count),
        "string_count": float(string_count),
    }


def build_feature_frame(sources: pd.Series) -> pd.DataFrame:
    metrics = pd.DataFrame([function_metrics(source) for source in sources], index=sources.index)
    without_comments = sources.map(lambda text: _COMMENT.sub(" ", text))
    return metrics.assign(
        code_text=without_comments,
        identifier_text=without_comments.map(
            lambda text: identifier_document(identifiers_in(text))
        ),
    )


def make_rule_classifier() -> Pipeline:
    """One regularised linear model per rule, the same family as RQ1's lowest trained rung."""
    transformer = ColumnTransformer(
        [
            ("numeric", StandardScaler(), NUMERIC_COLUMNS),
            (
                "code",
                TfidfVectorizer(
                    token_pattern=CODE_TOKEN_PATTERN,
                    lowercase=False,
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=20_000,
                    sublinear_tf=True,
                ),
                "code_text",
            ),
            (
                "identifiers",
                TfidfVectorizer(min_df=2, max_features=5_000, sublinear_tf=True),
                "identifier_text",
            ),
        ]
    )
    return Pipeline(
        [
            ("features", transformer),
            (
                "classifier",
                LogisticRegression(class_weight="balanced", max_iter=2000, solver="liblinear"),
            ),
        ]
    )
