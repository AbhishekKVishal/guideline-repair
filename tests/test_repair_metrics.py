import pandas as pd
import pytest

from guideline_repair.domain import Finding
from guideline_repair.evaluation.repair_metrics import (
    SonarIssue,
    compute_rates,
    issue_reduction_percent,
    judge_functions,
    parse_sonar_issues,
    rules_by_function,
)
from guideline_repair.evaluation.rq3_repair_experiment import routing_cost_table
from guideline_repair.repair.single_shot_repair import reindent, repair_file_single_shot

KEY = ("a.py", "f")


@pytest.fixture
def repaired(tmp_path):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return tmp_path


def _verdict(repaired_dir, before, after):
    return judge_functions({KEY: before}, {KEY: after} if after else {}, repaired_dir)[0]


def test_complete_requires_all_original_rules_gone_and_no_new_ones(repaired):
    verdict = _verdict(repaired, {"S1", "S2"}, set())
    assert verdict.resolved and verdict.safe and verdict.complete


def test_partial_fix_is_safe_but_not_resolved(repaired):
    verdict = _verdict(repaired, {"S1", "S2"}, {"S2"})
    assert not verdict.resolved
    assert verdict.safe
    assert not verdict.complete


def test_new_rule_is_resolved_but_not_safe(repaired):
    verdict = _verdict(repaired, {"S1"}, {"S9"})
    assert verdict.resolved
    assert not verdict.safe
    assert not verdict.complete


def test_unparsable_repair_fails_every_metric(tmp_path):
    (tmp_path / "a.py").write_text("def f(:\n", encoding="utf-8")
    verdict = _verdict(tmp_path, {"S1"}, set())
    assert not verdict.parses
    assert not (verdict.resolved or verdict.safe or verdict.complete)


def test_deleting_the_function_does_not_count_as_resolving_it(tmp_path):
    (tmp_path / "a.py").write_text("def other():\n    return 1\n", encoding="utf-8")
    verdict = _verdict(tmp_path, {"S1"}, set())
    assert verdict.parses and not verdict.exists
    assert not verdict.resolved and not verdict.complete


def test_rates_use_all_functions_as_denominator(repaired):
    verdicts = [
        _verdict(repaired, {"S1"}, set()),
        _verdict(repaired, {"S1"}, {"S1"}),
        _verdict(repaired, {"S1"}, {"S9"}),
        _verdict(repaired, {"S1", "S2"}, {"S2"}),
    ]
    rates = compute_rates(verdicts)
    assert rates.functions == 4
    assert rates.srsr == 25.0
    assert rates.oirr == 50.0
    assert rates.ssr == 75.0
    assert compute_rates([]).functions == 0


def test_issues_group_by_enclosing_function_and_skip_module_level(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n\n\ndef f():\n    return x\n", encoding="utf-8")
    issues = [
        SonarIssue("S1", "a.py", 1, "m", "MAJOR"),
        SonarIssue("S2", "a.py", 5, "m", "MAJOR"),
        SonarIssue("S3", "a.py", 5, "m", "MAJOR"),
    ]
    assert rules_by_function(tmp_path, issues) == {("a.py", "f"): {"S2", "S3"}}


def test_sonar_api_records_are_parsed_and_lineless_ones_dropped():
    raw = [
        {
            "rule": "python:S1",
            "component": "key:src/a.py",
            "line": 3,
            "message": "m",
            "severity": "MINOR",
        },
        {"rule": "python:S2", "component": "key:src/a.py", "message": "file-level"},
        {"rule": "python:S3", "component": "other:src/a.py", "line": 3},
    ]
    assert parse_sonar_issues(raw, "key") == [SonarIssue("python:S1", "src/a.py", 3, "m", "MINOR")]


def test_issue_reduction():
    assert issue_reduction_percent(200, 128) == 36.0
    assert issue_reduction_percent(0, 0) == 0.0


def test_reindent_fits_a_reply_to_a_method():
    assert (
        reindent("def run(self):\n    return 1\n", "    ") == "    def run(self):\n        return 1"
    )
    assert (
        reindent("    def run(self):\n        return 1", "    ")
        == "    def run(self):\n        return 1"
    )


def _sonar_finding(line, symbol, rule="python:S1"):
    return Finding("sonarqube", rule, "message", "a.py", line, symbol=symbol)


def test_single_shot_replaces_functions_without_shifting_earlier_ones(tmp_path):
    path = tmp_path / "a.py"
    path.write_text(
        "def first():\n    return 1\n\n\nclass A:\n    def second(self):\n        return 2\n",
        encoding="utf-8",
    )
    replies = iter(
        [
            "```python\ndef second(self):\n    value = 2\n    return value\n```",
            "```python\ndef first():\n    value = 1\n    return value\n```",
        ]
    )
    prompts = []

    def complete(prompt):
        prompts.append(prompt)
        return next(replies)

    outcome = repair_file_single_shot(
        path,
        "a.py",
        [_sonar_finding(2, "first"), _sonar_finding(7, "A.second")],
        complete,
    )
    assert outcome.functions_replaced == 2
    assert path.read_text(encoding="utf-8") == (
        "def first():\n    value = 1\n    return value\n\n\n"
        "class A:\n    def second(self):\n        value = 2\n        return value\n"
    )
    # The snippet is the code on the line the issue starts at, as in the replication package.
    assert "Code: return 2" in prompts[0]
    assert "Code: return 1" in prompts[1]


def test_single_shot_keeps_the_function_when_the_reply_has_no_code(tmp_path):
    path = tmp_path / "a.py"
    source = "def first():\n    return 1\n"
    path.write_text(source, encoding="utf-8")
    outcome = repair_file_single_shot(
        path, "a.py", [_sonar_finding(2, "first")], lambda _prompt: "I cannot help."
    )
    assert outcome.unusable_responses == 1
    assert path.read_text(encoding="utf-8") == source


def test_routing_cost_pairs_each_saving_with_recall():
    frame = pd.DataFrame(
        [
            {
                "configuration": "full_pipeline",
                "resolved_functions": 8,
                "prompt_tokens": 400,
                "completion_tokens": 100,
                "llm_calls": 5,
                "tool_seconds": 10.0,
            },
            {
                "configuration": "without_router",
                "resolved_functions": 10,
                "prompt_tokens": 800,
                "completion_tokens": 200,
                "llm_calls": 10,
                "tool_seconds": 20.0,
            },
        ]
    )
    table = routing_cost_table(frame)
    assert table["llm_call_saving"].iloc[0] == 0.5
    assert table["token_saving"].iloc[0] == 0.5
    assert table["recall_against_auditing_everything"].iloc[0] == 0.8
    assert table["calls_per_resolved"].iloc[0] == pytest.approx(5 / 8)
