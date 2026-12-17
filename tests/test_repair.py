import subprocess
import sys

import pytest

from guideline_repair.agents.repair_loop import RepairRequest, run_repair_loop
from guideline_repair.domain import Finding, Language
from guideline_repair.llm.usage_tracking import ModelCallTracker
from guideline_repair.repair.git_workspace import GitWorkspace, GitWorkspaceError
from guideline_repair.repair.patch_guards import added_suppressions, removed_functionality
from guideline_repair.repair.patch_verifier import PatchVerifier, write_atomically
from guideline_repair.repair.project_repair import ProjectRepairRun, RepairOptions
from guideline_repair.repair.prompts import build_single_shot_prompt, extract_code_block
from guideline_repair.repair.repair_reports import render_findings_report, render_repair_report
from guideline_repair.repair.test_runner import PytestRunner

GOOD_FIX = "```python\ndef add(first, second):\n    return first + second\n```"


def _tracker() -> ModelCallTracker:
    return ModelCallTracker(cache_dir=None)


def test_suppression_guard_flags_only_new_markers():
    assert added_suppressions("x = 1\n", "x = 1  # noqa\n") == ["# noqa"]
    assert added_suppressions("x = 1  # noqa\n", "x = 2  # noqa\n") == []
    assert added_suppressions("a()\n", "a()  # NOSONAR\n") == ["nosonar"]


def test_functionality_guard_detects_removed_public_definitions():
    original = "def keep():\n    pass\n\n\nclass A:\n    def run(self):\n        pass\n"
    assert "A.run" in removed_functionality(
        original, "def keep():\n    pass\n\n\nclass A:\n    pass\n", Language.PYTHON
    )
    assert removed_functionality(original, original, Language.PYTHON) is None


def test_functionality_guard_detects_gutted_bodies():
    body = "\n".join(f"    x{index} = {index}" for index in range(20))
    original = f"def run():\n{body}\n"
    assert "statement count" in removed_functionality(
        original, "def run():\n    return None\n", Language.PYTHON
    )


def test_code_block_extraction_prefers_language_tag():
    response = "```text\nnot code at all, and rather long\n```\n```python\nx = 1\n```"
    assert extract_code_block(response, Language.PYTHON) == "x = 1\n"
    assert extract_code_block("no block here", Language.PYTHON) is None


def test_baseline_prompt_matches_replication_package():
    finding = Finding("sonarqube", "python:S117", "Rename this", "a.py", 1, column=0)
    prompt = build_single_shot_prompt("def f(A):\n    return A", [finding])
    assert prompt.startswith(
        "Please help fix the following code issues:\n\npython:S117 - Rename this\nCode: def f(A):"
    )
    assert "Here's the code to fix:\n\ndef f(A):\n    return A" in prompt
    assert prompt.endswith("Wrap the code in ```python...```.")


def _request(project) -> RepairRequest:
    path = project / "calculator.py"
    from guideline_repair.analysis.composite import analyse_file

    findings = tuple(analyse_file(path, "calculator.py"))
    return RepairRequest(
        path,
        "calculator.py",
        Language.PYTHON,
        path.read_text(encoding="utf-8"),
        findings,
        findings,
        "",
    )


def test_loop_stops_at_first_accepted_patch(git_project, scripted_llm):
    model = scripted_llm(GOOD_FIX, "never used")
    outcome = run_repair_loop(model, _request(git_project), PatchVerifier(), _tracker())
    assert outcome.attempts == 1
    assert "import os" not in outcome.accepted_source
    assert len(model.requests) == 1


def test_loop_feeds_rejection_back_to_the_model(git_project, scripted_llm):
    suppressed = (
        "```python\nimport os  # noqa\n\n\ndef add(first, second):\n    return first + second\n```"
    )
    model = scripted_llm(suppressed, GOOD_FIX)
    outcome = run_repair_loop(model, _request(git_project), PatchVerifier(), _tracker())
    assert [verdict.stage for verdict in outcome.verdicts] == ["suppression", "accepted"]
    assert "silenced a finding" in str(model.requests[1].config.system_instruction)


def test_loop_gives_up_after_three_attempts(git_project, scripted_llm):
    broken = "```python\ndef add(first, second:\n```"
    model = scripted_llm(broken, broken, broken, GOOD_FIX)
    outcome = run_repair_loop(model, _request(git_project), PatchVerifier(), _tracker())
    assert outcome.accepted_source is None
    assert outcome.attempts == 3
    assert len(model.requests) == 3


def test_unchanged_reply_is_rejected_even_with_only_sonarqube_targets(git_project, scripted_llm):
    request = _request(git_project)
    sonar_target = Finding("sonarqube", "python:S1", "message", "calculator.py", 4, symbol="add")
    request = RepairRequest(
        request.file_path,
        request.display_path,
        request.language,
        request.source,
        (),
        (sonar_target,),
        "",
    )
    echo = f"```python\n{request.source}```"
    outcome = run_repair_loop(scripted_llm(echo, echo, echo), request, PatchVerifier(), _tracker())
    assert outcome.accepted_source is None
    assert {verdict.stage for verdict in outcome.verdicts} == {"unchanged"}


def test_repair_keeps_file_untouched_when_rejected(git_project, scripted_llm):
    original = (git_project / "calculator.py").read_text(encoding="utf-8")
    broken = "```python\ndef add(first, second:\n```"
    run = ProjectRepairRun(
        git_project,
        scripted_llm(broken, broken, broken),
        options=RepairOptions(use_router=False),
        tracker=_tracker(),
        file_filter=["calculator.py"],
    )
    run.run()
    assert run.outcomes[0].status == "rejected"
    assert (git_project / "calculator.py").read_text(encoding="utf-8") == original


def test_failing_tests_reject_a_patch_and_restore_the_file(git_project, scripted_llm):
    wrong = "```python\ndef add(first, second):\n    return first - second\n```"
    original = (git_project / "calculator.py").read_text(encoding="utf-8")
    run = ProjectRepairRun(
        git_project,
        scripted_llm(wrong, wrong, wrong),
        options=RepairOptions(use_router=False),
        test_runner=PytestRunner(
            __import__("pathlib").Path(sys.executable), git_project, ("-s",), 120
        ),
        tracker=_tracker(),
        file_filter=["calculator.py"],
    )
    run.run()
    assert run.outcomes[0].status == "rejected"
    assert "tests" in run.outcomes[0].rejection_stages
    assert (git_project / "calculator.py").read_text(encoding="utf-8") == original


def test_verified_patch_lands_on_a_branch_only(git_project, scripted_llm):
    workspace = GitWorkspace(git_project, "guideline-repair/test")
    run = ProjectRepairRun(
        git_project,
        scripted_llm(GOOD_FIX),
        options=RepairOptions(use_router=False),
        workspace=workspace,
        tracker=_tracker(),
        file_filter=["calculator.py"],
    )
    outcomes = run.run()
    assert outcomes[0].status == "repaired"
    assert [item.rule_id for item in outcomes[0].delta.fixed] == ["F401"]
    assert outcomes[0].usage.calls == 1

    main = subprocess.run(
        ["git", "show", "main:calculator.py"],
        cwd=git_project,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "import os" in main.stdout
    assert "import os" not in (git_project / "calculator.py").read_text(encoding="utf-8")


def test_workspace_refuses_uncommitted_changes(git_project):
    (git_project / "calculator.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(GitWorkspaceError, match="uncommitted"):
        GitWorkspace(git_project).start_branch()


def test_router_skips_low_priority_files_without_calling_the_model(git_project, scripted_llm):
    from guideline_repair.domain import RankedFinding

    model = scripted_llm("never used")
    run = ProjectRepairRun(
        git_project,
        model,
        ranker=lambda _path, findings: [RankedFinding(item, 0.1) for item in findings],
        options=RepairOptions(use_router=True, priority_threshold=0.5),
        tracker=_tracker(),
        file_filter=["calculator.py"],
    )
    assert run.run()[0].status == "skipped_by_router"
    assert not model.requests


def test_cache_replays_without_a_new_model_call(git_project, scripted_llm, tmp_path):
    first_tracker = ModelCallTracker(cache_dir=tmp_path / "cache")
    first_model = scripted_llm(GOOD_FIX)
    run_repair_loop(first_model, _request(git_project), PatchVerifier(), first_tracker)
    second_tracker = ModelCallTracker(cache_dir=tmp_path / "cache")
    second_model = scripted_llm("should not be used")
    outcome = run_repair_loop(second_model, _request(git_project), PatchVerifier(), second_tracker)
    assert outcome.accepted_source is not None
    assert not second_model.requests
    assert second_tracker.cache_hits == 1
    # Replays keep the recorded cost, so RQ4's figures survive a resumed experiment.
    assert second_tracker.usage.total_tokens == first_tracker.usage.total_tokens > 0


def test_atomic_write_replaces_content_and_leaves_no_temp_file(tmp_path):
    path = tmp_path / "file.py"
    path.write_text("old", encoding="utf-8")
    write_atomically(path, "new")
    assert path.read_text(encoding="utf-8") == "new"
    assert [item.name for item in tmp_path.iterdir()] == ["file.py"]


def test_reports_list_fixed_new_and_left(git_project, scripted_llm):
    run = ProjectRepairRun(
        git_project,
        scripted_llm(GOOD_FIX),
        options=RepairOptions(use_router=False),
        tracker=_tracker(),
        file_filter=["calculator.py"],
    )
    outcomes = run.run()
    assert "F401" in render_findings_report(outcomes)
    assert "Fixed: **1**" in render_repair_report(outcomes)
