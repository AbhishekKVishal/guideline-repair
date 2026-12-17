import numpy as np
import pandas as pd
import pytest

from guideline_repair.evaluation.ranking_metrics import (
    overall_metrics,
    per_rule_metrics,
    precision_at_fraction,
    rule_macro_f1,
)
from guideline_repair.evaluation.statistics import (
    a12_magnitude,
    holm_adjust,
    mcnemar_test,
    vargha_delaney_a12,
    wilcoxon_rank_sum,
)


def test_a12_known_values():
    assert vargha_delaney_a12([3, 4], [1, 2]) == 1.0
    assert vargha_delaney_a12([1, 2], [3, 4]) == 0.0
    assert vargha_delaney_a12([1, 2], [1, 2]) == 0.5
    assert a12_magnitude(0.5) == "negligible"
    assert a12_magnitude(0.95) == "large"
    assert a12_magnitude(0.05) == "large"


def test_rank_sum_detects_complete_separation():
    result = wilcoxon_rank_sum(list(range(10, 20)), list(range(10)))
    assert result.p_value < 0.001
    assert result.a12 == 1.0


def test_mcnemar_counts_discordant_pairs():
    truth = [1, 1, 1, 0, 0, 0]
    first = [1, 1, 0, 0, 0, 1]
    second = [1, 0, 1, 1, 0, 1]
    result = mcnemar_test(truth, first, second)
    assert (result.only_first_correct, result.only_second_correct) == (2, 1)


def test_mcnemar_flags_a_clearly_better_classifier():
    truth = np.array([1, 0] * 100)
    result = mcnemar_test(truth, truth, np.where(np.arange(200) < 60, 1 - truth, truth))
    assert result.only_first_correct == 60
    assert result.p_value < 0.001


def test_holm_adjustment_is_monotone_and_capped():
    adjusted = holm_adjust([0.01, 0.04, 0.9])
    assert adjusted == pytest.approx([0.03, 0.08, 0.9])
    assert holm_adjust([]) == []


def test_precision_at_fraction_uses_top_scores():
    labels = np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 0])
    scores = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0])
    assert precision_at_fraction(labels, scores, 0.2) == 1.0
    assert precision_at_fraction(labels, scores[::-1], 0.2) == 0.0


def test_constant_scores_do_not_reward_row_order():
    labels = np.array([1] * 50 + [0] * 50)
    assert 0.2 <= precision_at_fraction(labels, np.zeros(100), 0.2) <= 0.8


def test_overall_metrics_perfect_classifier():
    labels = np.array([0, 1, 0, 1])
    metrics = overall_metrics(labels, labels.astype(float), labels)
    assert metrics["f1"] == 1.0
    assert metrics["auroc"] == 1.0


def test_rule_macro_f1_weights_rules_equally_and_applies_minimum_support():
    frame = pd.DataFrame(
        {
            "rule": ["common"] * 100 + ["uncommon"] * 20 + ["rare"] * 5,
            "label": [1] * 100 + [1] * 20 + [1] * 5,
            "prediction": [1] * 100 + [0] * 20 + [1] * 5,
        }
    )
    assert rule_macro_f1(frame) == 0.5
    assert set(per_rule_metrics(frame)["rule"]) == {"common", "uncommon"}
