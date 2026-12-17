"""Combine the issues the dataset recorded with the rule checker's findings into cleaner labels.

The dataset's positives are SonarQube's own findings, so they are kept. Its negatives are the
weak part: a rule that was not enabled for a project or release leaves every violation of it
unrecorded. The rule checker (``analysis.python_rule_checks``) applies each rule to every file
alike, so its findings can fill those gaps, but only where the check really implements the
same rule as SonarQube.

That is measured per rule on the training projects, with two numbers:

- *agreement*: the share of the dataset's recorded issues that the check also finds. A check
  that misses many of them is not applying the same rule.
- *precision*: within releases where SonarQube demonstrably had the rule switched on (it
  recorded at least one issue of it there), the share of the check's findings that SonarQube
  also recorded. A check that flags much more than SonarQube did is broader than the rule.

A check that passes both is *trusted*: its extra findings outside those releases are then
mostly issues the dataset failed to record. For a trusted rule the label becomes "recorded
or checked"; for every other rule it stays "recorded", exactly as before. The test projects
play no part in choosing trusted rules.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from hybrid_repair.analysis.python_rule_checks import CHECKED_RULES

LABEL_MODES = ("dataset", "auto", "checker")


def _positives(column: pd.Series, rule: str) -> pd.Series:
    return column.map(lambda rules: rule in rules)


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else float("nan")


def checker_agreement(frame: pd.DataFrame) -> pd.DataFrame:
    """Per checked rule on ``frame``: recorded, checked and shared positives, agreement, and
    precision in the releases where the rule was demonstrably switched on."""
    groups = (
        [frame["project"], frame["release"]]
        if {"project", "release"} <= set(frame.columns)
        else [pd.Series(0, index=frame.index)]
    )
    rows = []
    for rule in sorted(CHECKED_RULES):
        recorded = _positives(frame["rules"], rule)
        checked = _positives(frame["checked_rules"], rule)
        active = recorded.groupby(groups).transform("any")
        both = int((recorded & checked).sum())
        rows.append(
            {
                "rule": rule,
                "recorded": int(recorded.sum()),
                "checked": int(checked.sum()),
                "both": both,
                "agreement": _ratio(both, int(recorded.sum())),
                "precision": _ratio(
                    int((recorded & checked & active).sum()), int((checked & active).sum())
                ),
                "checked_only": int((checked & ~recorded).sum()),
            }
        )
    return pd.DataFrame(rows)


def trusted_rules(
    agreement: pd.DataFrame,
    mode: str,
    min_recorded: int,
    min_agreement: float,
    min_precision: float,
) -> list[str]:
    if mode not in LABEL_MODES:
        raise ValueError(f"labels.python_labels must be one of {LABEL_MODES}, not {mode!r}")
    if mode == "dataset":
        return []
    if mode == "checker":
        return sorted(CHECKED_RULES)
    selected = agreement[
        (agreement["recorded"] >= min_recorded)
        & (agreement["agreement"] >= min_agreement)
        & (agreement["precision"] >= min_precision)
    ]
    return sorted(selected["rule"])


def merge_labels(recorded: Iterable[str], checked: Iterable[str], trusted: set[str]) -> list[str]:
    return sorted(set(recorded) | (set(checked) & trusted))


def apply_label_policy(
    frame: pd.DataFrame, settings: dict
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Return the frame with cleaned ``rules`` (the originals kept as ``dataset_rules``),
    the per-rule agreement report, and the trusted rules."""
    label_settings = settings["labels"]
    agreement = checker_agreement(frame[frame["split"] == "train"])
    trusted = trusted_rules(
        agreement,
        label_settings["python_labels"],
        label_settings["min_recorded_positives"],
        label_settings["min_agreement"],
        label_settings["min_precision"],
    )
    trusted_set = set(trusted)
    cleaned = frame.assign(
        dataset_rules=frame["rules"],
        rules=[
            merge_labels(recorded, checked, trusted_set)
            for recorded, checked in zip(frame["rules"], frame["checked_rules"], strict=True)
        ],
    )
    agreement["trusted"] = agreement["rule"].isin(trusted_set)
    for split in ("train", "test"):
        part = cleaned[cleaned["split"] == split]
        agreement[f"{split}_recorded"] = [
            int(_positives(part["dataset_rules"], rule).sum()) for rule in agreement["rule"]
        ]
        agreement[f"{split}_cleaned"] = [
            int(_positives(part["rules"], rule).sum()) for rule in agreement["rule"]
        ]
    return cleaned, agreement, trusted
