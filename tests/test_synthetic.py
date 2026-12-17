import shutil

import numpy as np
import pandas as pd
import pytest

from guideline_repair.analysis.javascript_analyser import ESLINT_ENTRY
from guideline_repair.synthetic.duplicate_cascade import (
    CascadeThresholds,
    DuplicateIndex,
    ast_skeleton,
    filter_duplicates,
    normalised_hash,
)
from guideline_repair.synthetic.pair_generation import CodePair, oracle_verdict, parse_pairs
from guideline_repair.synthetic.threshold_calibration import (
    LABEL_COLUMN,
    best_threshold,
    calibrate,
)

ORIGINAL = "function add(first, second) {\n  return first + second;\n}\n"
REFORMATTED = "function add(first,second){ // sum\n return first+second; }\n"
RENAMED = "function plus(a, b) {\n  return a + b;\n}\n"
DIFFERENT = (
    "function greet(name) {\n  if (!name) { throw new Error('x'); }\n  return `hi ${name}`;\n}\n"
)

requires_eslint = pytest.mark.skipif(
    shutil.which("node") is None or not ESLINT_ENTRY.exists(), reason="ESLint is not installed"
)


def test_normalised_hash_ignores_whitespace_and_comments():
    assert normalised_hash(ORIGINAL) == normalised_hash(REFORMATTED)
    assert normalised_hash(ORIGINAL) != normalised_hash(RENAMED)


def test_skeleton_survives_alpha_renaming_but_not_structure_changes():
    assert ast_skeleton(ORIGINAL) == ast_skeleton(RENAMED)
    assert ast_skeleton(ORIGINAL) != ast_skeleton(DIFFERENT)


def test_cascade_reports_the_first_matching_stage():
    index = DuplicateIndex(CascadeThresholds())
    index.add(ORIGINAL)
    assert index.first_matching_stage(REFORMATTED) == "normalised_hash"
    assert index.first_matching_stage(RENAMED) == "ast_skeleton"
    assert index.first_matching_stage(DIFFERENT) is None


def test_near_duplicates_are_caught_by_minhash():
    body = "\n".join(f"  const value{i} = compute({i}) + offset{i};" for i in range(40))
    base = f"function run(offset) {{\n{body}\n}}\n"
    # One extra statement changes the skeleton but leaves almost every shingle intact.
    near = base.replace("function run(offset) {\n", "function run(offset) {\n  log(offset);\n")
    index = DuplicateIndex(CascadeThresholds())
    index.add(base)
    assert index.first_matching_stage(near) == "minhash"


def test_embedding_stage_uses_the_supplied_embedder():
    def embedder(sources):
        return np.array(
            [[1.0, 0.0] if "add" in item or "sum" in item else [0.0, 1.0] for item in sources]
        )

    index = DuplicateIndex(CascadeThresholds(), embedder)
    index.add(ORIGINAL)
    paraphrase = (
        "function sum(values) {\n  let t = 0;\n"
        "  for (const v of values) { t += v; }\n  return t;\n}\n"
    )
    assert index.first_matching_stage(paraphrase) == "embedding"
    assert index.first_matching_stage(DIFFERENT) is None


def test_two_passes_separate_redundancy_from_leakage():
    real = DuplicateIndex(CascadeThresholds())
    real.add(DIFFERENT)
    kept, report = filter_duplicates(
        [ORIGINAL, REFORMATTED, DIFFERENT, RENAMED], real, CascadeThresholds()
    )
    assert kept == [0]
    assert report.leaked_by_stage == {"normalised_hash": 1}
    assert report.redundant_by_stage == {"normalised_hash": 1, "ast_skeleton": 1}
    assert report.candidates == 4
    assert report.retained == 1


def test_pair_parsing_reads_the_required_format():
    response = (
        "Here you go:\n```javascript\n// VIOLATING\nvar a = 1;\n```\n"
        "```javascript\n// COMPLIANT\nconst a = 1;\n```\n"
    )
    assert parse_pairs(response, "no-var") == [CodePair("no-var", "var a = 1;", "const a = 1;")]
    assert parse_pairs("no code here", "no-var") == []


@requires_eslint
def test_oracle_requires_the_violation_and_its_absence():
    assert (
        oracle_verdict(
            CodePair("no-var", "var a = 1;\nexport { a };", "const a = 1;\nexport { a };")
        )
        == "confirmed"
    )
    assert (
        oracle_verdict(
            CodePair("no-var", "const a = 1;\nexport { a };", "const b = 2;\nexport { b };")
        )
        == "not_violating"
    )
    assert (
        oracle_verdict(CodePair("no-var", "var a = 1;\nexport { a };", "var b = 2;\nexport { b };"))
        == "not_compliant"
    )
    assert oracle_verdict(CodePair("no-var", "function (", "const a = 1;")) == "syntax_error"
    assert oracle_verdict(CodePair("no-var", "var a;", "var a;")) == "identical"


def test_best_threshold_maximises_f1():
    scores = np.array([0.9, 0.85, 0.8, 0.5, 0.2])
    labels = np.array([True, True, True, False, False])
    assert best_threshold(scores, labels) == 0.8


def test_thresholds_stay_provisional_until_a_person_finishes_labelling(tmp_path):
    path = tmp_path / "sheet.csv"
    assert calibrate(path).calibrated is False

    sheet = pd.DataFrame(
        {
            "minhash_jaccard": np.linspace(0, 1, 200),
            "embedding_cosine": np.linspace(0, 1, 200),
            LABEL_COLUMN: [""] * 200,
        }
    )
    sheet.to_csv(path, index=False)
    assert calibrate(path).calibrated is False

    sheet[LABEL_COLUMN] = ["yes" if value > 0.75 else "no" for value in sheet["minhash_jaccard"]]
    sheet.to_csv(path, index=False)
    result = calibrate(path)
    assert result.calibrated is True
    assert 0.74 < result.minhash_jaccard < 0.77
