"""Run the RQ1 ladder. The two costly rungs are opt-in.

Usage:
    python scripts/run_rq1_ranking_ladder.py
    python scripts/run_rq1_ranking_ladder.py --with-code-model
    python scripts/run_rq1_ranking_ladder.py --with-code-model --with-llm
"""

from __future__ import annotations

import argparse
import time

import pandas as pd

from guideline_repair.data.survival_dataset import load_finding_records
from guideline_repair.evaluation.rq1_ranking_ladder import (
    OUTPUT_DIR,
    RungResult,
    load_settings,
    run_rq1,
)


def run_code_model_rung(records: pd.DataFrame, settings: dict) -> RungResult:
    from guideline_repair.ranking.code_model import CodeModelConfig, FineTunedCodeClassifier

    rq1 = settings["rq1"]
    config = CodeModelConfig(
        model_name=rq1["code_model"],
        max_tokens=rq1["code_model_max_tokens"],
        epochs=rq1["code_model_epochs"],
        batch_size=rq1["code_model_batch_size"],
        learning_rate=rq1["code_model_learning_rate"],
        seed=settings["random_seed"],
        trainable_encoder_layers=rq1["code_model_trainable_layers"],
    )
    folds_dir = OUTPUT_DIR / "code_model_folds"
    folds_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    train_seconds = predict_seconds = 0.0
    for project in sorted(records["project"].unique()):
        fold_path = folds_dir / f"{project}.parquet"
        if fold_path.exists():
            # Each fold takes a long time on a CPU, so finished ones are kept across restarts.
            fold = pd.read_parquet(fold_path)
        else:
            train = records[records["project"] != project]
            test = records[records["project"] == project]
            classifier = FineTunedCodeClassifier(config)
            started = time.perf_counter()
            classifier.fit(train, train["label"].to_numpy())
            fold_train_seconds = time.perf_counter() - started
            started = time.perf_counter()
            scores = classifier.predict_proba(test)[:, 1]
            fold_predict_seconds = time.perf_counter() - started
            fold = test[["project", "rule", "label", "disappearance_kind"]].assign(
                score=scores,
                prediction=(scores >= 0.5).astype(int),
                record_index=test.index,
                fold_train_seconds=fold_train_seconds,
                fold_predict_seconds=fold_predict_seconds,
            )
            fold.to_parquet(fold_path)
            print(f"code model: finished fold {project} in {fold_train_seconds:.0f}s", flush=True)
        train_seconds += float(fold["fold_train_seconds"].iloc[0])
        predict_seconds += float(fold["fold_predict_seconds"].iloc[0])
        parts.append(fold.drop(columns=["fold_train_seconds", "fold_predict_seconds"]))
    return RungResult("fine_tuned_code_model", pd.concat(parts), train_seconds, predict_seconds)


def run_llm_rung(records: pd.DataFrame, settings: dict) -> RungResult:
    from guideline_repair.llm.gemini_model import build_gemini_model, complete_prompt
    from guideline_repair.llm.usage_tracking import ModelCallTracker, RequestPacer
    from guideline_repair.ranking.llm_ranker import predict_with_llm

    per_project = settings["rq1"]["llm_records_per_project"]
    sampled = records.groupby(["project", "label"], group_keys=False).sample(
        n=per_project // 2, random_state=settings["random_seed"]
    )
    model = build_gemini_model()
    tracker = ModelCallTracker(namespace="rq1", pacer=RequestPacer(10))

    def complete(prompt: str, system: str) -> str:
        return complete_prompt(model, prompt, tracker, system, temperature=0.0)

    started = time.perf_counter()
    scores, unusable = predict_with_llm(sampled, complete)
    predictions = sampled[["project", "rule", "label", "disappearance_kind"]].assign(
        score=scores, prediction=(scores >= 0.5).astype(int), record_index=sampled.index
    )
    return RungResult(
        "prompted_llm",
        predictions,
        0.0,
        time.perf_counter() - started,
        {
            "llm_calls": tracker.usage.calls,
            "llm_tokens": tracker.usage.total_tokens,
            "llm_unusable_answers": unusable,
            "llm_sample_balanced_by_label": True,
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-code-model", action="store_true")
    parser.add_argument("--with-llm", action="store_true")
    arguments = parser.parse_args()

    settings = load_settings()
    records = load_finding_records().reset_index(drop=True)
    extra = []
    if arguments.with_code_model:
        extra.append(run_code_model_rung(records, settings))
    if arguments.with_llm:
        extra.append(run_llm_rung(records, settings))
    result = run_rq1(records, extra)
    columns = [
        "rung",
        "records",
        "mean_project_auroc",
        "auroc_ci95_low",
        "auroc_ci95_high",
        "mean_project_precision_at_20pct",
        "mean_project_f1",
        "rule_macro_f1",
        "train_seconds_total",
        "predict_ms_per_record",
    ]
    print(result["summary"][columns].round(3).to_string(index=False))
    print(f"Results written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
