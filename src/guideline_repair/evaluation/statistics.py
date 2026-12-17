"""Statistical tests named in the proposal: McNemar, Wilcoxon rank-sum, Vargha-Delaney."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np
from scipy import stats
from statsmodels.stats.contingency_tables import mcnemar as statsmodels_mcnemar
from statsmodels.stats.multitest import multipletests


@dataclass(frozen=True)
class McNemarResult:
    only_first_correct: int
    only_second_correct: int
    statistic: float
    p_value: float

    def to_dict(self) -> dict:
        return asdict(self)


def mcnemar_test(
    truth: Sequence[int], first: Sequence[int], second: Sequence[int]
) -> McNemarResult:
    """Compare two classifiers on paired predictions.

    Uses the exact binomial form when there are few discordant pairs (under 25), where
    the chi-squared approximation is unreliable.
    """
    truth_array, first_array, second_array = map(np.asarray, (truth, first, second))
    first_correct = first_array == truth_array
    second_correct = second_array == truth_array
    only_first = int(np.sum(first_correct & ~second_correct))
    only_second = int(np.sum(~first_correct & second_correct))
    table = [
        [int(np.sum(first_correct & second_correct)), only_first],
        [only_second, int(np.sum(~first_correct & ~second_correct))],
    ]
    exact = only_first + only_second < 25
    result = statsmodels_mcnemar(table, exact=exact, correction=not exact)
    return McNemarResult(only_first, only_second, float(result.statistic), float(result.pvalue))


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Holm-corrected p-values for a family of pairwise comparisons."""
    if not p_values:
        return []
    return [float(value) for value in multipletests(list(p_values), method="holm")[1]]


def vargha_delaney_a12(first: Sequence[float], second: Sequence[float]) -> float:
    """Probability that a value from ``first`` beats one from ``second``; ties count half."""
    first_array = np.asarray(first, dtype=float)
    second_array = np.asarray(second, dtype=float)
    if not len(first_array) or not len(second_array):
        return float("nan")
    wins = np.sum(first_array[:, None] > second_array[None, :])
    ties = np.sum(first_array[:, None] == second_array[None, :])
    return float((wins + 0.5 * ties) / (len(first_array) * len(second_array)))


def a12_magnitude(a12: float) -> str:
    """Conventional thresholds of Vargha and Delaney (2000)."""
    distance = abs(a12 - 0.5)
    if distance < 0.06:
        return "negligible"
    if distance < 0.14:
        return "small"
    if distance < 0.21:
        return "medium"
    return "large"


@dataclass(frozen=True)
class RankSumResult:
    statistic: float
    p_value: float
    a12: float
    magnitude: str

    def to_dict(self) -> dict:
        return asdict(self)


def wilcoxon_rank_sum(first: Sequence[float], second: Sequence[float]) -> RankSumResult:
    """Two-sided Wilcoxon rank-sum test with its Vargha-Delaney effect size."""
    statistic, p_value = stats.mannwhitneyu(first, second, alternative="two-sided")
    a12 = vargha_delaney_a12(first, second)
    return RankSumResult(float(statistic), float(p_value), a12, a12_magnitude(a12))
