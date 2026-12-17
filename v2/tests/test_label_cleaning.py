import pandas as pd

from hybrid_repair.data.label_cleaning import (
    apply_label_policy,
    checker_agreement,
    merge_labels,
    trusted_rules,
)

SETTINGS = {
    "labels": {
        "python_labels": "auto",
        "min_recorded_positives": 2,
        "min_agreement": 0.5,
        "min_precision": 0.6,
    }
}


def corpus() -> pd.DataFrame:
    # S117: the check finds both recorded issues and one the dataset missed -> trusted.
    # S1481: the check finds neither recorded issue -> not trusted.
    # The function S117's check adds (row 3) is in release r2, where no S117 was recorded.
    return pd.DataFrame(
        {
            "project": ["p"] * 4 + ["t"],
            "release": ["r1", "r1", "r2", "r2", "r1"],
            "split": ["train"] * 4 + ["test"],
            "rules": [["python:S117"], ["python:S117", "python:S1481"], ["python:S1481"], [], []],
            "checked_rules": [
                ["python:S117"],
                ["python:S117"],
                [],
                ["python:S117", "python:S1481"],
                ["python:S117"],
            ],
        }
    )


def test_agreement_is_the_share_of_recorded_issues_the_check_finds():
    report = checker_agreement(corpus()[corpus()["split"] == "train"]).set_index("rule")
    assert report.loc["python:S117", "agreement"] == 1.0
    assert report.loc["python:S117", "checked_only"] == 1
    assert report.loc["python:S1481", "agreement"] == 0.0


def test_only_agreeing_checks_are_trusted():
    report = checker_agreement(corpus())
    assert trusted_rules(report, "auto", 2, 0.5, 0.6) == ["python:S117"]
    assert trusted_rules(report, "dataset", 2, 0.5, 0.6) == []


def test_a_check_broader_than_the_rule_is_not_trusted():
    # Release r1 had S117 switched on (one recorded issue) yet the check flags three
    # functions there: precision 1/3, so its extra findings elsewhere are not believed.
    frame = pd.DataFrame(
        {
            "project": ["p"] * 4,
            "release": ["r1", "r1", "r1", "r2"],
            "split": ["train"] * 4,
            "rules": [["python:S117"], [], [], []],
            "checked_rules": [["python:S117"]] * 4,
        }
    )
    report = checker_agreement(frame).set_index("rule")
    assert report.loc["python:S117", "agreement"] == 1.0
    assert round(report.loc["python:S117", "precision"], 2) == 0.33
    assert trusted_rules(report.reset_index(), "auto", 1, 0.5, 0.6) == []


def test_recorded_issues_are_never_dropped():
    assert merge_labels(["python:S1481"], ["python:S117"], {"python:S117"}) == [
        "python:S117",
        "python:S1481",
    ]
    assert merge_labels(["python:S1481"], ["python:S5806"], {"python:S117"}) == ["python:S1481"]


def test_policy_adds_trusted_findings_and_keeps_the_originals():
    cleaned, report, trusted = apply_label_policy(corpus(), SETTINGS)
    assert trusted == ["python:S117"]
    # The fourth function: S117 was missed by the dataset; S1481 is from an untrusted check.
    assert cleaned.loc[3, "rules"] == ["python:S117"]
    assert cleaned.loc[3, "dataset_rules"] == []
    # Test rows are cleaned the same way, but played no part in choosing what to trust.
    assert cleaned.loc[4, "rules"] == ["python:S117"]
    s117 = report.set_index("rule").loc["python:S117"]
    assert (s117["train_recorded"], s117["train_cleaned"]) == (2, 3)
