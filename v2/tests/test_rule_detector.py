import numpy as np

from hybrid_repair.analysis.code_units import PYTHON, extract_units
from hybrid_repair.detection.detector_evaluation import per_rule_scores, tune_thresholds
from hybrid_repair.detection.rule_detector import (
    TfidfRuleDetector,
    label_matrix,
    language_mask,
    load_detector,
    rule_language,
)

RULES = ["python:S117", "python:S1135", "eslint:no-var"]


def _functions(count: int) -> tuple[list[str], list[str], list[list[str]]]:
    """camelCase locals break S117; TODO comments break S1135; JavaScript uses var."""
    sources, languages, labels = [], [], []
    for index in range(count):
        kind = index % 4
        if kind == 0:
            sources.append(
                f"def f{index}(x):\n    totalValue{index} = x + 1\n    return totalValue{index}\n"
            )
            labels.append(["python:S117"])
        elif kind == 1:
            sources.append(f"def g{index}(x):\n    # TODO: handle {index}\n    return x\n")
            labels.append(["python:S1135"])
        elif kind == 2:
            sources.append(
                f"def h{index}(x):\n    total_value = x * {index}\n    return total_value\n"
            )
            labels.append([])
        elif index % 8 == 3:
            sources.append(f"function k{index}(x) {{\n  var y = x + {index};\n  return y;\n}}\n")
            labels.append(["eslint:no-var"])
        else:
            sources.append(f"function m{index}(x) {{\n  const y = x * {index};\n  return y;\n}}\n")
            labels.append([])
        languages.append("javascript" if kind == 3 else PYTHON)
    return sources, languages, labels


def test_rule_language_and_mask():
    assert rule_language("python:S117") == "python"
    assert rule_language("eslint:no-var") == "javascript"
    assert language_mask(["python", "javascript"], RULES).tolist() == [[1, 1, 0], [0, 0, 1]]


def test_detector_learns_rules_and_never_crosses_languages(tmp_path):
    sources, languages, labels = _functions(80)
    matrix = label_matrix(labels, RULES)
    detector = TfidfRuleDetector(RULES, max_features=500).fit(sources, languages, matrix)
    probabilities = detector.predict_proba(sources, languages)
    python_rows = np.array(languages) == "python"
    assert (probabilities[python_rows, 2] == 0).all()
    assert (probabilities[~python_rows, :2] == 0).all()

    detector.thresholds = tune_thresholds(probabilities, matrix, languages, RULES, 0.5, 3)
    scores = per_rule_scores(detector, _frame(sources, languages), matrix)
    assert (scores["f1"] > 0.9).all()

    detector.save(tmp_path)
    loaded = load_detector(tmp_path)
    assert loaded.thresholds == detector.thresholds
    found = loaded.detect(extract_units(sources[0], PYTHON, min_lines=1), PYTHON)
    assert [item.rule_id for item in found] == ["python:S117"]


def _frame(sources, languages):
    import pandas as pd

    return pd.DataFrame({"source": sources, "language": languages})


def test_thresholds_default_when_validation_has_too_few_positives():
    probabilities = np.array([[0.9], [0.1]])
    labels = np.array([[1], [0]])
    assert tune_thresholds(probabilities, labels, ["python"] * 2, ["python:S1"], 0.5, 3) == {
        "python:S1": 0.5
    }
