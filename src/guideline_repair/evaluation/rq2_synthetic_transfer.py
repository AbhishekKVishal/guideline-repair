"""RQ2: can verified synthetic JavaScript stand in for real labelled JavaScript?

All arms are scored on the same held-out real functions. The task differs from RQ1 by
necessity: synthetic pairs have no development history to mine, so the shared label here
is "does this function violate rule R", with the analyser as oracle.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score

from guideline_repair.data.javascript_corpus import (
    label_functions,
    load_rule_config,
    sample_evaluation_set,
)
from guideline_repair.evaluation.rq1_ranking_ladder import load_settings
from guideline_repair.features.javascript_function_features import (
    build_feature_frame,
    make_rule_classifier,
)
from guideline_repair.paths import PROCESSED_DATA_DIR, RESULTS_DIR
from guideline_repair.synthetic.pair_generation import read_pairs

OUTPUT_DIR = RESULTS_DIR / "rq2"
SYNTHETIC_PAIRS_PATH = PROCESSED_DATA_DIR / "synthetic_javascript_pairs.jsonl"
MINIMUM_POSITIVES_TO_SCORE = 5
MINIMUM_POSITIVES_TO_TRAIN = 2


def label_synthetic_functions(pairs_path: Path, rule_ids: Sequence[str]) -> pd.DataFrame:
    """Lint every synthetic function, so each gets a label for all rules, not just its own."""
    pairs = read_pairs(pairs_path)
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary) / "synthetic"
        directory.mkdir()
        for index, pair in enumerate(pairs):
            (directory / f"violating_{index}.js").write_text(pair.violating, encoding="utf-8")
            (directory / f"compliant_{index}.js").write_text(pair.compliant, encoding="utf-8")
        rows = label_functions("synthetic", directory, rule_ids)
        shutil.rmtree(directory)
    # A pair's own label is trusted over a nested helper's row: keep the outermost function.
    frame = pd.DataFrame(rows)
    return frame.sort_values("start_line").drop_duplicates("file_path").reset_index(drop=True)


def fit_per_rule(train: pd.DataFrame, rule_ids: Sequence[str]) -> dict[str, object]:
    features = build_feature_frame(train["source"])
    models: dict[str, object] = {}
    for rule in rule_ids:
        labels = train[rule].to_numpy()
        if (
            labels.sum() >= MINIMUM_POSITIVES_TO_TRAIN
            and (1 - labels).sum() >= MINIMUM_POSITIVES_TO_TRAIN
        ):
            models[rule] = make_rule_classifier().fit(features, labels)
    return models


def score_arm(
    arm: str,
    train: pd.DataFrame,
    test: pd.DataFrame,
    rule_ids: Sequence[str],
    test_features: pd.DataFrame,
) -> list[dict]:
    """Per-rule scores. A rule the arm has no data for predicts all-negative and scores 0."""
    models = fit_per_rule(train, rule_ids)
    rows = []
    for rule in rule_ids:
        truth = test[rule].to_numpy()
        if truth.sum() < MINIMUM_POSITIVES_TO_SCORE:
            continue
        model = models.get(rule)
        predicted = (
            model.predict(test_features) if model is not None else np.zeros(len(test), dtype=int)
        )
        rows.append(
            {
                "arm": arm,
                "rule": rule,
                "support": int(truth.sum()),
                "training_positives": int(train[rule].sum()),
                "precision": float(precision_score(truth, predicted, zero_division=0)),
                "recall": float(recall_score(truth, predicted, zero_division=0)),
                "f1": float(f1_score(truth, predicted, zero_division=0)),
            }
        )
    return rows


def run_rq2(corpus: pd.DataFrame, synthetic_path: Path = SYNTHETIC_PAIRS_PATH) -> dict:
    settings = load_settings()
    seed = settings["random_seed"]
    rule_ids = [item["id"] for item in load_rule_config()["rules"]]
    rq2 = settings["rq2"]
    test = sample_evaluation_set(corpus, rule_ids, rq2["evaluation_functions"], seed)
    real_pool = corpus[corpus["split"] == "training"].sample(frac=1.0, random_state=seed)
    test_features = build_feature_frame(test["source"])

    rows: list[dict] = []
    full_real = real_pool
    rows += score_arm("real_only_full", full_real, test, rule_ids, test_features)

    # Real labelling effort on its own: the curve synthetic data has to beat.
    sizes = [size for size in rq2["increment_sizes"] if size > 0]
    for size in sizes:
        rows += score_arm(f"real_only_{size}", real_pool.head(size), test, rule_ids, test_features)

    has_synthetic = synthetic_path.exists()
    if has_synthetic:
        synthetic = label_synthetic_functions(synthetic_path, rule_ids)
        rows += score_arm("synthetic_only", synthetic, test, rule_ids, test_features)
        for size in sizes:
            combined = pd.concat([synthetic, real_pool.head(size)], ignore_index=True)
            rows += score_arm(f"synthetic_plus_{size}", combined, test, rule_ids, test_features)

    table = pd.DataFrame(rows)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUTPUT_DIR / "per_rule_scores.csv", index=False)
    summary = (
        table.groupby("arm")["f1"]
        .agg(["mean", "count"])
        .rename(columns={"mean": "macro_f1", "count": "rules_scored"})
    )
    summary.to_csv(OUTPUT_DIR / "arm_summary.csv")

    result = {
        "evaluation_functions": len(test),
        "evaluation_repositories": sorted(test["repository"].unique()),
        "real_training_functions": len(real_pool),
        "real_training_repositories": sorted(real_pool["repository"].unique()),
        "rule_positives_in_evaluation": {rule: int(test[rule].sum()) for rule in rule_ids},
        "real_only_macro_f1": float(summary.loc["real_only_full", "macro_f1"]),
        "synthetic_available": has_synthetic,
    }
    if has_synthetic:
        result["synthetic_only_macro_f1"] = float(summary.loc["synthetic_only", "macro_f1"])
        result["transfer_gap"] = result["real_only_macro_f1"] - result["synthetic_only_macro_f1"]
    (OUTPUT_DIR / "transfer_summary.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    return result
