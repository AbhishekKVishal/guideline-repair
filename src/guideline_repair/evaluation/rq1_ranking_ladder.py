"""RQ1: where along the ladder does accuracy-per-cost bend?

Every rung is tested leave-one-project-out, so a score always comes from a model that has
never seen that project. RQ4's offline routing curve reuses the same predictions.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import roc_auc_score

from guideline_repair.evaluation.ranking_metrics import (
    overall_metrics,
    per_rule_metrics,
    rule_macro_f1,
)
from guideline_repair.evaluation.statistics import holm_adjust, mcnemar_test
from guideline_repair.paths import CONFIG_DIR, MODELS_DIR, RESULTS_DIR
from guideline_repair.ranking.feature_models import (
    RulePriorBaseline,
    SeverityBaseline,
    make_boosting_model,
    make_linear_model,
)

OUTPUT_DIR = RESULTS_DIR / "rq1"
PRIORITY_MODEL_PATH = MODELS_DIR / "priority_ranker.joblib"


def load_settings() -> dict:
    return yaml.safe_load((CONFIG_DIR / "experiment_settings.yaml").read_text(encoding="utf-8"))


@dataclass
class RungResult:
    name: str
    predictions: pd.DataFrame
    train_seconds: float = 0.0
    predict_seconds: float = 0.0
    extra: dict = field(default_factory=dict)


def leave_one_project_out(
    records: pd.DataFrame, name: str, factory: Callable[[], object], threshold: float = 0.5
) -> RungResult:
    """Fit on all other projects and predict the held-out one, for each project in turn."""
    parts = []
    train_seconds = predict_seconds = 0.0
    for project in sorted(records["project"].unique()):
        train = records[records["project"] != project]
        test = records[records["project"] == project]
        model = factory()
        started = time.perf_counter()
        model.fit(train, train["label"].to_numpy())
        train_seconds += time.perf_counter() - started
        started = time.perf_counter()
        scores = model.predict_proba(test)[:, 1]
        predict_seconds += time.perf_counter() - started
        predictions = (
            model.predict(test)
            if isinstance(model, SeverityBaseline | RulePriorBaseline)
            else (scores >= threshold).astype(int)
        )
        parts.append(
            test[["project", "rule", "label", "disappearance_kind"]].assign(
                score=scores, prediction=predictions, record_index=test.index
            )
        )
    return RungResult(name, pd.concat(parts), train_seconds, predict_seconds)


def per_project_table(result: RungResult) -> pd.DataFrame:
    rows = [
        {
            "rung": result.name,
            "project": project,
            **overall_metrics(
                group["label"].to_numpy(), group["score"].to_numpy(), group["prediction"].to_numpy()
            ),
        }
        for project, group in result.predictions.groupby("project")
    ]
    return pd.DataFrame(rows)


def bootstrap_mean_project_auroc(
    predictions: pd.DataFrame, repetitions: int = 1000, seed: int = 0
) -> tuple[float, float]:
    """95% interval for mean per-project AUROC, resampling records within each project."""
    generator = np.random.default_rng(seed)
    projects = [
        (group["label"].to_numpy(), group["score"].to_numpy())
        for _, group in predictions.groupby("project")
    ]
    means = []
    for _ in range(repetitions):
        values = []
        for labels, scores in projects:
            chosen = generator.integers(0, len(labels), len(labels))
            if len(np.unique(labels[chosen])) == 2:
                values.append(roc_auc_score(labels[chosen], scores[chosen]))
        means.append(np.mean(values))
    low, high = np.percentile(means, [2.5, 97.5])
    return float(low), float(high)


def summarise_rung(result: RungResult) -> dict:
    """Headline numbers are per-project averages; pooled numbers are misleading here.

    Leave-one-project-out makes scores anti-correlated with a project's base rate: holding
    out a project that acts on many findings lowers the training rate its records are scored
    against. Pooling across projects therefore pushes AUROC below chance even for a useless
    model, so a pooled figure is reported only to document that effect.
    """
    frame = result.predictions
    pooled = overall_metrics(
        frame["label"].to_numpy(), frame["score"].to_numpy(), frame["prediction"].to_numpy()
    )
    projects = per_project_table(result)
    low, high = bootstrap_mean_project_auroc(frame)
    return {
        "rung": result.name,
        "records": pooled["records"],
        "mean_project_auroc": float(projects["auroc"].mean()),
        "project_auroc_std": float(projects["auroc"].std()),
        "auroc_ci95_low": low,
        "auroc_ci95_high": high,
        "mean_project_average_precision": float(projects["average_precision"].mean()),
        "mean_project_precision_at_20pct": float(projects["precision_at_20pct"].mean()),
        "mean_project_precision": float(projects["precision"].mean()),
        "mean_project_recall": float(projects["recall"].mean()),
        "mean_project_f1": float(projects["f1"].mean()),
        "mean_project_class_macro_f1": float(projects["class_macro_f1"].mean()),
        "rule_macro_f1": rule_macro_f1(frame),
        "pooled_auroc_biased": pooled["auroc"],
        "train_seconds_total": round(result.train_seconds, 2),
        "predict_ms_per_record": round(1000 * result.predict_seconds / max(len(frame), 1), 4),
        **result.extra,
    }


def temporal_holdout(records: pd.DataFrame, factory: Callable[[], object]) -> pd.DataFrame:
    """Secondary analysis: does a project's own early history help predict its later releases?

    Trains on the first 70% of a project's releases plus all other projects. Projects whose
    later releases contain only one class cannot be scored and are reported as such.
    """
    rows = []
    for project, group in records.groupby("project"):
        cutoff = group["release_index"].quantile(0.7)
        test = group[group["release_index"] > cutoff]
        train = pd.concat(
            [group[group["release_index"] <= cutoff], records[records["project"] != project]]
        )
        scorable = test["label"].nunique() == 2 and len(test) >= 20
        auroc = float("nan")
        if scorable:
            model = factory()
            model.fit(train, train["label"].to_numpy())
            auroc = float(roc_auc_score(test["label"], model.predict_proba(test)[:, 1]))
        rows.append(
            {
                "project": project,
                "test_records": len(test),
                "test_positive_rate": float(test["label"].mean()) if len(test) else float("nan"),
                "auroc": auroc,
                "scorable": scorable,
            }
        )
    return pd.DataFrame(rows)


def pairwise_mcnemar(results: list[RungResult]) -> pd.DataFrame:
    """Pairwise McNemar tests on the records two rungs share, Holm-corrected as a family."""
    rows = []
    for first, second in combinations(results, 2):
        left = first.predictions.set_index("record_index")
        right = second.predictions.set_index("record_index")
        shared = left.index.intersection(right.index)
        outcome = mcnemar_test(
            left.loc[shared, "label"],
            left.loc[shared, "prediction"],
            right.loc[shared, "prediction"],
        )
        rows.append(
            {
                "first": first.name,
                "second": second.name,
                "paired_records": len(shared),
                **outcome.to_dict(),
            }
        )
    table = pd.DataFrame(rows)
    table["p_value_holm"] = holm_adjust(table["p_value"].tolist())
    return table


def routing_curve(
    predictions: pd.DataFrame, fractions: list[float], rung: str = ""
) -> pd.DataFrame:
    """Offline RQ4: send each project's top-scored fraction to the LLM, and measure recall.

    Routing ranks within a project because scores are not comparable across projects (see
    ``summarise_rung``). Random routing would give recall equal to the routed fraction, so
    ``recall_lift`` is the only part of the saving that the model actually earned.
    """
    ranks = predictions.groupby("project")["score"].rank(pct=True, method="first")
    rows = []
    for fraction in fractions:
        routed = ranks > 1 - fraction
        per_project = (
            predictions.assign(routed=routed)
            .groupby("project")
            .apply(
                lambda group: (
                    group.loc[group["routed"], "label"].sum() / max(group["label"].sum(), 1)
                ),
                include_groups=False,
            )
        )
        recall = float(per_project.mean())
        rows.append(
            {
                "rung": rung,
                "routed_fraction": fraction,
                "llm_calls_saved_fraction": 1 - fraction,
                "actioned_recall": recall,
                "recall_lost": 1 - recall,
                "recall_if_random": fraction,
                "recall_lift": recall - fraction,
            }
        )
    return pd.DataFrame(rows)


def run_rq1(
    records: pd.DataFrame,
    extra_rungs: list[RungResult] | None = None,
    output_dir: Path = OUTPUT_DIR,
) -> dict:
    """Fit and score the feature-based rungs, then write every result table."""
    settings = load_settings()
    rq1 = settings["rq1"]
    seed = settings["random_seed"]
    records = records.reset_index(drop=True)
    for column in ("identifier_text", "comment_text"):
        records[column] = records[column].fillna("")

    rungs = [
        leave_one_project_out(records, "severity_baseline", SeverityBaseline),
        leave_one_project_out(records, "rule_prior_baseline", RulePriorBaseline),
        leave_one_project_out(
            records,
            "regularised_linear",
            lambda: make_linear_model(rq1["linear_regularisation_c"], rq1["tfidf_max_features"]),
        ),
        leave_one_project_out(
            records,
            "gradient_boosting",
            lambda: make_boosting_model(seed, rq1["tfidf_max_features"]),
        ),
        *(extra_rungs or []),
    ]

    output_dir.mkdir(parents=True, exist_ok=True)
    summary = pd.DataFrame([summarise_rung(item) for item in rungs])
    summary.to_csv(output_dir / "ladder_summary.csv", index=False)
    pairwise_mcnemar(rungs).to_csv(output_dir / "pairwise_mcnemar.csv", index=False)
    pd.concat([per_project_table(item) for item in rungs]).to_csv(
        output_dir / "per_project_metrics.csv", index=False
    )

    for rung in rungs:
        per_rule_metrics(rung.predictions).assign(rung=rung.name).to_csv(
            output_dir / f"per_rule_{rung.name}.csv", index=False
        )
        rung.predictions.to_parquet(output_dir / f"predictions_{rung.name}.parquet")

    # Threat to validity: a label conflates a real fix with a deleted file or function.
    in_place = records[records["disappearance_kind"].isin(["survived", "fixed_in_place"])]
    sensitivity = [
        leave_one_project_out(
            in_place,
            "gradient_boosting_fixed_in_place_only",
            lambda: make_boosting_model(seed, rq1["tfidf_max_features"]),
        ),
        leave_one_project_out(in_place, "rule_prior_fixed_in_place_only", RulePriorBaseline),
    ]
    pd.DataFrame([summarise_rung(item) for item in sensitivity]).to_csv(
        output_dir / "sensitivity_fixed_in_place.csv", index=False
    )
    records["disappearance_kind"].value_counts().rename("findings").to_csv(
        output_dir / "disappearance_kinds.csv"
    )

    temporal_holdout(
        records,
        lambda: make_linear_model(rq1["linear_regularisation_c"], rq1["tfidf_max_features"]),
    ).to_csv(output_dir / "temporal_holdout_linear.csv", index=False)

    # Every rung that scored every record, so the curves are directly comparable.
    complete_rungs = [item for item in rungs if len(item.predictions) == len(records)]
    pd.concat(
        [
            routing_curve(item.predictions, settings["rq4"]["routed_fractions"], item.name)
            for item in complete_rungs
        ]
    ).to_csv(output_dir / "routing_curve_offline.csv", index=False)

    # Deploy the cheapest model that is not beaten on the primary metric. The choice uses
    # the same folds it is reported on, so its figure is slightly optimistic.
    deployable = make_linear_model(rq1["linear_regularisation_c"], rq1["tfidf_max_features"])
    deployable.fit(records, records["label"].to_numpy())
    MODELS_DIR.mkdir(exist_ok=True)
    joblib.dump(deployable, PRIORITY_MODEL_PATH)

    (output_dir / "dataset_summary.json").write_text(
        json.dumps(
            {
                "findings": len(records),
                "functions": int(records["function_id"].nunique()),
                "projects": records["project"].value_counts().to_dict(),
                "rules": int(records["rule"].nunique()),
                "positive_rate": float(records["label"].mean()),
                "positive_rate_by_project": records.groupby("project")["label"]
                .mean()
                .round(4)
                .to_dict(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"summary": summary}
