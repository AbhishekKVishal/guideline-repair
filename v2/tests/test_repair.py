import json

from hybrid_repair.analysis.code_units import PYTHON, CodeUnit
from hybrid_repair.detection.rule_detector import Detection
from hybrid_repair.domain import LLM_SOURCE, MODEL_SOURCE, Issue
from hybrid_repair.repair.file_fixer import fix_source
from hybrid_repair.repair.file_validation import rejection_reasons
from hybrid_repair.repair.issue_collection import parse_review, without_duplicates
from hybrid_repair.repair.project_fixer import RunOptions, fix_project
from hybrid_repair.repair.prompts import extract_code, fix_prompt

ORIGINAL = (
    "def total(items):\n    lineTotal = 0\n    for item in items:\n"
    "        lineTotal += item\n    return lineTotal\n"
)
FIXED = ORIGINAL.replace("lineTotal", "line_total")


class StubDetector:
    """Flags S117 on every function, as a trained detector would on camelCase locals."""

    def detect(self, units: list[CodeUnit], language: str) -> list[Detection]:
        return [Detection(unit, "python:S117", 0.9) for unit in units]


def _review(issues: list[dict]):
    return lambda _source: json.dumps({"issues": issues})


def test_review_parsing_keeps_only_well_formed_issues():
    issues = parse_review(
        'Here: {"issues": [{"line": 3, "rule": "python:S1192", "message": "dup"},'
        ' {"line": 4}, {"rule": "x", "message": "no line"}]}'
    )
    assert [(item.rule_id, item.line) for item in issues] == [("python:S1192", 3), ("x", None)]
    assert parse_review("not json") == []


def test_llm_issues_already_reported_by_the_model_are_dropped():
    model = [Issue("python:S117", "m", MODEL_SOURCE, line=1, end_line=5, symbol="total")]
    llm = [
        Issue("python:S117", "same", LLM_SOURCE, line=2),
        Issue("python:S1192", "other", LLM_SOURCE, line=2),
        Issue("python:S1192", "repeat", LLM_SOURCE, line=2),
    ]
    assert [item.message for item in without_duplicates(model, llm)] == ["other"]


def test_prompt_lists_both_sources_and_extract_takes_the_code_block():
    prompt = fix_prompt(
        PYTHON,
        [Issue("python:S117", "naming", MODEL_SOURCE, 1, 5, "total", 0.91)],
        [Issue("python:S1192", "duplicated literal", LLM_SOURCE, 3)],
    )
    assert "trained guideline model" in prompt and "code review" in prompt
    assert "model confidence 0.91" in prompt and "noqa" in prompt
    assert extract_code("Sure:\n```python\nx = 1\n```\n") == "x = 1\n"
    assert extract_code("no code") is None


def test_validation_rejects_unsafe_rewrites():
    assert rejection_reasons(ORIGINAL, FIXED, PYTHON) == []
    assert "syntax error" in rejection_reasons(ORIGINAL, "def total(:\n", PYTHON)[0]
    suppressed = ORIGINAL.replace("lineTotal = 0", "lineTotal = 0  # noqa")
    assert "suppression" in rejection_reasons(ORIGINAL, suppressed, PYTHON)[0]
    renamed = FIXED.replace("def total", "def compute_total")
    assert "total" in rejection_reasons(ORIGINAL, renamed, PYTHON)[0]


def test_fix_sends_model_and_review_issues_with_the_file_attached(scripted_llm):
    llm = scripted_llm(
        review=_review([{"line": 2, "rule": "python:S1481", "message": "unused"}]),
        fix=lambda _source, _prompt: f"```python\n{FIXED}```",
    )
    outcome = fix_source(ORIGINAL, "a.py", PYTHON, StubDetector(), llm)
    assert outcome.result.status == "fixed"
    assert outcome.fixed_source == FIXED
    fix_call = llm.calls[1]
    assert fix_call["file"].content == ORIGINAL and fix_call["file"].name == "a.py"
    assert "[python:S117]" in fix_call["prompt"] and "[python:S1481]" in fix_call["prompt"]


def test_rejected_attempt_is_retried_with_the_reason(scripted_llm):
    answers = iter(["```python\ndef total(:\n```", f"```python\n{FIXED}```"])
    llm = scripted_llm(fix=lambda _source, _prompt: next(answers))
    outcome = fix_source(ORIGINAL, "a.py", PYTHON, StubDetector(), llm, max_attempts=2)
    assert outcome.result.status == "fixed" and outcome.result.attempts == 2
    assert "syntax error" in llm.calls[-1]["prompt"]


def test_no_issues_means_no_fix_call(scripted_llm):
    llm = scripted_llm()
    outcome = fix_source(ORIGINAL, "a.py", PYTHON, None, llm)
    assert outcome.result.status == "no_issues" and len(llm.calls) == 1


def test_project_run_replaces_files_keeps_originals_and_reverts_on_test_failure(
    tmp_path, scripted_llm
):
    project = tmp_path / "project"
    (project / "pkg").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "pkg" / "good.py").write_text(ORIGINAL, encoding="utf-8")
    (project / "pkg" / "breaks.py").write_text(ORIGINAL, encoding="utf-8")
    (project / "tests" / "test_x.py").write_text(ORIGINAL, encoding="utf-8")

    def fix(source: str, prompt: str) -> str:
        return f"```python\n{FIXED}```"

    # The "test suite" fails once breaks.py has changed.
    checker = tmp_path / "check.py"
    checker.write_text(
        "import pathlib, sys\n"
        f"text = pathlib.Path(r'{project / 'pkg' / 'breaks.py'}').read_text()\n"
        "sys.exit(0 if 'lineTotal' in text else 1)\n",
        encoding="utf-8",
    )
    import sys

    options = RunOptions(
        languages={".py": PYTHON},
        excluded_directories=["tests"],
        test_command=f'"{sys.executable}" "{checker}"',
    )
    report_dir = tmp_path / "report"
    run = fix_project(
        project,
        StubDetector(),
        scripted_llm(fix=fix),
        options,
        report_dir,
        progress=lambda _m: None,
    )

    statuses = {item.path: item.status for item in run.files}
    assert statuses == {"pkg/breaks.py": "reverted", "pkg/good.py": "fixed"}
    assert (project / "pkg" / "good.py").read_text(encoding="utf-8") == FIXED
    assert (project / "pkg" / "breaks.py").read_text(encoding="utf-8") == ORIGINAL
    assert (report_dir / "originals" / "pkg" / "good.py").read_text(encoding="utf-8") == ORIGINAL
    assert (project / "tests" / "test_x.py").read_text(encoding="utf-8") == ORIGINAL
    assert (report_dir / "fix_run.md").exists() and (report_dir / "fix_run.json").exists()


def test_advisory_run_changes_nothing(tmp_path, scripted_llm):
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.py").write_text(ORIGINAL, encoding="utf-8")
    llm = scripted_llm()
    options = RunOptions(languages={".py": PYTHON}, excluded_directories=[], advisory=True)
    run = fix_project(
        project, StubDetector(), llm, options, tmp_path / "r", progress=lambda _m: None
    )
    assert run.files[0].status == "advisory"
    assert (project / "a.py").read_text(encoding="utf-8") == ORIGINAL
    assert len(llm.calls) == 1
