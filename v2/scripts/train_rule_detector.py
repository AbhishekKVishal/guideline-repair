"""Train the rule detector on the training corpus, tune thresholds, and score it.

Training uses the train split; each rule's decision threshold is chosen on the validation
split; scores are reported on the test split, which for Python is whole held-out projects
and for JavaScript is real functions from repositories never trained on. Python is scored
against the cleaned labels and, separately, against the issues the dataset recorded.

Usage:
    python v2/scripts/train_rule_detector.py                     # TF-IDF model, minutes
    python v2/scripts/train_rule_detector.py --model transformer # fine-tuned CodeBERTa, ~1 h on CPU
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter

import pandas as pd

from hybrid_repair.data.training_corpus import corpus_summary, load_training_corpus
from hybrid_repair.detection.detector_evaluation import (
    per_rule_scores,
    summarise_scores,
    tune_thresholds,
)
from hybrid_repair.detection.rule_detector import TfidfRuleDetector, label_matrix
from hybrid_repair.paths import DETECTOR_REPORTS_DIR
from hybrid_repair.runtime import detector_directory
from hybrid_repair.settings import load_settings


def build_detector(kind: str, rules: list[str], settings: dict):
    detector_settings = settings["detector"]
    if kind == "tfidf":
        tfidf = detector_settings["tfidf"]
        return TfidfRuleDetector(
            rules,
            max_features=tfidf["max_features"],
            ngram_max=tfidf["ngram_max"],
            regularisation_c=tfidf["regularisation_c"],
            default_threshold=detector_settings["default_threshold"],
            seed=settings["random_seed"],
        )
    from hybrid_repair.detection.transformer_detector import (
        TransformerRuleDetector,
        TransformerSettings,
    )

    return TransformerRuleDetector(
        rules,
        TransformerSettings(**detector_settings["transformer"], seed=settings["random_seed"]),
        default_threshold=detector_settings["default_threshold"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["tfidf", "transformer"], default="tfidf")
    arguments = parser.parse_args()

    settings = load_settings()
    detector_settings = settings["detector"]
    corpus = load_training_corpus()
    splits = {
        name: corpus[corpus["split"] == name].reset_index(drop=True)
        for name in ("train", "validation", "test")
    }

    support = Counter(rule for rules in splits["train"]["rules"] for rule in rules)
    rules = sorted(
        rule for rule, count in support.items() if count >= detector_settings["min_rule_support"]
    )
    minimum = detector_settings["min_rule_support"]
    print(f"{len(rules)} rules with at least {minimum} training positives")
    labels = {name: label_matrix(frame["rules"].tolist(), rules) for name, frame in splits.items()}

    detector = build_detector(arguments.model, rules, settings)
    started = time.perf_counter()
    train = splits["train"]
    detector.fit(train["source"].tolist(), train["language"].tolist(), labels["train"])
    train_seconds = time.perf_counter() - started
    print(f"Trained on {len(train):,} functions in {train_seconds:.0f} s")

    validation = splits["validation"]
    detector.thresholds = tune_thresholds(
        detector.predict_proba(validation["source"].tolist(), validation["language"].tolist()),
        labels["validation"],
        validation["language"].tolist(),
        rules,
        detector_settings["default_threshold"],
        detector_settings["min_validation_positives"],
    )

    output_dir = DETECTOR_REPORTS_DIR / arguments.model
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries = []
    test = splits["test"]
    # Python is scored twice: against the cleaned labels it was trained on, and against only
    # the issues SonarQube recorded in the dataset, which is comparable with earlier runs.
    recorded = label_matrix(test["dataset_rules"].tolist(), rules)
    for origin, label, truth in (
        ("dataset", "python_held_out_projects", labels["test"]),
        ("dataset", "python_held_out_projects_recorded_issues", recorded),
        ("real", "javascript_real_held_out", labels["test"]),
    ):
        selected = (test["origin"] == origin).to_numpy()
        if not selected.any():
            continue
        scores = per_rule_scores(detector, test[selected].reset_index(drop=True), truth[selected])
        if scores.empty:
            # No rule of this language was trained (e.g. no synthetic JavaScript yet).
            summaries.append(summarise_scores(scores, label))
            continue
        scores = scores.merge(
            pd.DataFrame({"rule": list(support), "training_positives": list(support.values())}),
            on="rule",
            how="left",
        )
        scores.sort_values("f1", ascending=False).to_csv(
            output_dir / f"per_rule_{label}.csv", index=False
        )
        summaries.append(summarise_scores(scores, label))

    synthetic = train[train["origin"] == "synthetic"]
    synthetic_rows = int((synthetic["language"] == "javascript").sum())
    result = {
        "model": arguments.model,
        "python_labels": settings["labels"]["python_labels"],
        "rules": len(rules),
        "python_rules": sum(rule.startswith("python:") for rule in rules),
        "javascript_rules": sum(rule.startswith("eslint:") for rule in rules),
        "training_functions": len(train),
        "synthetic_python_functions": int((synthetic["language"] == "python").sum()),
        "synthetic_javascript_functions": synthetic_rows,
        "train_seconds": round(train_seconds, 1),
        "test": summaries,
        "corpus": corpus_summary(corpus).to_dict("records"),
    }
    (output_dir / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    detector.save(detector_directory(arguments.model))
    print(json.dumps(result["test"], indent=2))
    if not synthetic_rows:
        print("No synthetic JavaScript in the corpus: JavaScript files get LLM review only.")
    print(f"Saved to {detector_directory(arguments.model)}; scores in {output_dir}")


if __name__ == "__main__":
    main()
