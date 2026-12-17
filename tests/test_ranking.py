import numpy as np
import pandas as pd
import pytest

from guideline_repair.domain import Finding
from guideline_repair.evaluation.rq1_ranking_ladder import (
    RungResult,
    leave_one_project_out,
    routing_curve,
    summarise_rung,
    temporal_holdout,
)
from guideline_repair.ranking.feature_models import (
    RulePriorBaseline,
    SeverityBaseline,
    make_linear_model,
)
from guideline_repair.ranking.llm_ranker import parse_probability, predict_with_llm
from guideline_repair.ranking.priority_router import canonical_rule, findings_to_records


def _records(rows_per_project: int = 40) -> pd.DataFrame:
    """Synthetic findings where rule A is usually acted on and rule B rarely is."""
    generator = np.random.default_rng(0)
    rows = []
    for project in ("alpha", "beta", "gamma"):
        for index in range(rows_per_project):
            rule = "A" if index % 2 == 0 else "B"
            rows.append(
                {
                    "project": project,
                    "rule": rule,
                    "severity": "MAJOR",
                    "issue_type": "CODE_SMELL",
                    "label": int(generator.random() < (0.9 if rule == "A" else 0.1)),
                    "disappearance_kind": "fixed_in_place",
                    "release_index": index,
                    "identifier_text": "parse value" if rule == "A" else "format name",
                    "comment_text": "handles the edge case",
                    "lines_of_code": 10.0,
                    "parameter_count": 2.0,
                    "max_nesting_depth": 1.0,
                    "cognitive_complexity": 3.0,
                    "comment_ratio": 0.0,
                    "return_count": 1.0,
                    "call_count": 2.0,
                    "has_docstring": 0.0,
                    "is_method": 0.0,
                    "is_private": 0.0,
                    "is_async": 0.0,
                    "file_line_count": 100.0,
                    "file_function_count": 5.0,
                }
            )
    return pd.DataFrame(rows)


def test_severity_baseline_cannot_separate_rules_but_rule_prior_can():
    records = _records()
    severity = summarise_rung(leave_one_project_out(records, "severity", SeverityBaseline))
    prior = summarise_rung(leave_one_project_out(records, "prior", RulePriorBaseline))
    assert severity["mean_project_auroc"] == pytest.approx(0.5)
    assert prior["mean_project_auroc"] > 0.8


def test_leave_one_project_out_scores_every_record_once():
    records = _records()
    result = leave_one_project_out(records, "linear", lambda: make_linear_model(1.0, 50))
    assert sorted(result.predictions["record_index"]) == list(records.index)


def test_unseen_rule_falls_back_to_the_training_rate():
    train = _records()
    model = RulePriorBaseline().fit(train, train["label"].to_numpy())
    unseen = pd.DataFrame({"rule": ["never-seen"]})
    assert model.predict_proba(unseen)[0, 1] == pytest.approx(train["label"].mean())


def _result(labels, scores) -> RungResult:
    frame = pd.DataFrame(
        {
            "project": "alpha",
            "rule": "A",
            "label": labels,
            "disappearance_kind": "survived",
            "score": scores,
            "prediction": [int(item >= 0.5) for item in scores],
            "record_index": range(len(labels)),
        }
    )
    return RungResult("test", frame)


def test_routing_curve_measures_lift_over_random():
    perfect = _result([1, 1, 0, 0], [0.9, 0.8, 0.2, 0.1]).predictions
    row = routing_curve(perfect, [0.5], "perfect").iloc[0]
    assert row["actioned_recall"] == 1.0
    assert row["recall_lift"] == 0.5
    assert row["llm_calls_saved_fraction"] == 0.5

    useless = _result([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]).predictions
    assert routing_curve(useless, [0.5], "useless").iloc[0]["actioned_recall"] == 0.0


def test_routing_ranks_within_each_project_not_across_them():
    # A global threshold would send only beta; each project should send its own top half.
    frame = pd.DataFrame(
        {
            "project": ["alpha", "alpha", "beta", "beta"],
            "label": [1, 0, 1, 0],
            "score": [0.2, 0.1, 0.9, 0.8],
        }
    )
    assert routing_curve(frame, [0.5]).iloc[0]["actioned_recall"] == 1.0


def test_temporal_holdout_flags_projects_it_cannot_score():
    records = _records(rows_per_project=100)
    records.loc[(records["project"] == "alpha") & (records["release_index"] > 50), "label"] = 0
    table = temporal_holdout(records, lambda: make_linear_model(1.0, 50)).set_index("project")
    assert not table.loc["alpha", "scorable"]
    assert np.isnan(table.loc["alpha", "auroc"])
    assert table.loc["beta", "scorable"]


def test_analyser_rules_map_to_the_rule_the_model_was_trained_on():
    def finding(tool, rule):
        return Finding(tool, rule, "m", "a.py", 1)

    assert canonical_rule(finding("ruff", "F841")) == "python:S1481"
    assert canonical_rule(finding("radon", "RADON-CC")) == "python:S3776"
    assert canonical_rule(finding("sonarqube", "python:S117")) == "python:S117"
    assert canonical_rule(finding("bandit", "B602")) == "unmapped"


def test_router_features_match_what_training_produced(tmp_path):
    path = tmp_path / "a.py"
    path.write_text(
        "CONSTANT = 1\n\n\nclass A:\n    def run(self, traceCtx):\n"
        "        # note\n        return traceCtx\n",
        encoding="utf-8",
    )
    findings = [
        Finding("ruff", "N803", "m", "a.py", 5, symbol="A.run"),
        Finding("ruff", "E501", "m", "a.py", 1),
    ]
    records = findings_to_records(path, findings)
    in_function = records.iloc[0]
    assert in_function["rule"] == "python:S117"
    assert in_function["parameter_count"] == 2
    assert in_function["is_method"] == 1
    assert "context" in in_function["identifier_text"]
    assert in_function["comment_text"] == "note"
    assert records.iloc[1]["lines_of_code"] == 0


def test_llm_probability_parsing_rejects_bad_answers():
    assert parse_probability('Sure: {"probability": 0.8}') == 0.8
    assert parse_probability('{"probability": 1.8}') is None
    assert parse_probability("I think likely") is None


def test_unusable_llm_answers_score_as_chance_rather_than_being_dropped():
    records = pd.DataFrame(
        [
            {
                "function_source": "def f(): pass",
                "rule": "R",
                "severity": "MAJOR",
                "message": "m",
                "file_path": "a.py",
            }
        ]
        * 2
    )
    answers = iter(['{"probability": 0.9}', "no idea"])
    scores, unusable = predict_with_llm(records, lambda _prompt, _system: next(answers))
    assert scores.tolist() == [0.9, 0.5]
    assert unusable == 1
