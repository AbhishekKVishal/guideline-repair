"""RQ3 and RQ4: the pipeline against the baseline, an ablation, and routing's cost saving.

Each configuration runs three times on the same files of the same projects. SonarQube scans
the untouched baseline once per project and each repaired copy once, so its cost stays per
project rather than per iteration. Results are saved after each run, so an interrupted
experiment resumes where it stopped.
"""

from __future__ import annotations

import json
import random
import shutil
import stat
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from guideline_repair.analysis.python_analysers import cyclomatic_complexity_total
from guideline_repair.analysis.python_symbols import locate_symbol
from guideline_repair.data.subject_projects import SubjectProject, test_runner_for
from guideline_repair.domain import Finding
from guideline_repair.evaluation.repair_metrics import (
    SonarIssue,
    compute_rates,
    issue_reduction_percent,
    judge_functions,
    parse_sonar_issues,
    rules_by_function,
)
from guideline_repair.evaluation.sonarqube_service import SonarQubeClient
from guideline_repair.evaluation.statistics import holm_adjust, wilcoxon_rank_sum
from guideline_repair.llm.gemini_model import complete_prompt
from guideline_repair.llm.usage_tracking import ModelCallTracker, RequestPacer
from guideline_repair.paths import RESULTS_DIR, WORKSPACE_DIR
from guideline_repair.repair.project_repair import (
    ProjectRepairRun,
    RepairOptions,
    rank_without_model,
)
from guideline_repair.repair.single_shot_repair import repair_file_single_shot
from guideline_repair.repair.test_runner import new_failures

OUTPUT_DIR = RESULTS_DIR / "rq3"
RUNS_DIR = WORKSPACE_DIR / "repair_runs"
BASELINE_SCANS_DIR = OUTPUT_DIR / "baseline_scans"

FULL_PIPELINE = "full_pipeline"
SINGLE_SHOT = "single_shot_baseline"
PIPELINE_OPTIONS = {
    FULL_PIPELINE: RepairOptions(),
    "without_retrieval": RepairOptions(use_retrieval=False),
    "without_router": RepairOptions(use_router=False),
    "without_verification": RepairOptions(use_verification=False),
}
CONFIGURATIONS = [SINGLE_SHOT, *PIPELINE_OPTIONS]
# Reported separately by [1], which found them unsuited to function-scoped repair.
RULES_EXCLUDED_IN_SENSITIVITY = {"python:S1192", "python:S930"}


def _remove_tree(path: Path) -> None:
    """Delete a working copy, clearing the read-only flag git sets on its object files."""

    def clear_and_retry(function, target, _exc) -> None:
        Path(target).chmod(stat.S_IWRITE)
        function(target)

    if path.exists():
        shutil.rmtree(path, onexc=clear_and_retry)


def fresh_copy(subject: SubjectProject, target: Path) -> None:
    _remove_tree(target)
    shutil.copytree(
        subject.source_dir, target, ignore=shutil.ignore_patterns(".scannerwork", "__pycache__")
    )


def baseline_scan(subject: SubjectProject, client: SonarQubeClient) -> list[SonarIssue]:
    """One scan of the untouched project, stored so it is never repeated."""
    BASELINE_SCANS_DIR.mkdir(parents=True, exist_ok=True)
    cache = BASELINE_SCANS_DIR / f"{subject.name}.json"
    key = f"baseline-{subject.name}"
    if not cache.exists():
        client.scan(key, subject.source_dir)
        cache.write_text(json.dumps(client.fetch_issues(key)), encoding="utf-8")
    return parse_sonar_issues(json.loads(cache.read_text(encoding="utf-8")), key)


def sample_target_files(
    subject: SubjectProject, issues: list[SonarIssue], count: int, seed: int
) -> list[str]:
    """The same production files for every configuration, chosen before any repair runs."""
    candidates = sorted(
        {
            issue.path
            for issue in issues
            if any(
                issue.path == root or issue.path.startswith(f"{root}/")
                for root in subject.source_roots
            )
            and (subject.source_dir / issue.path).suffix == ".py"
        }
    )
    generator = random.Random(f"{seed}-{subject.name}")
    return sorted(generator.sample(candidates, min(count, len(candidates))))


def sonar_findings_for(project_dir: Path, issues: list[SonarIssue]) -> dict[str, list[Finding]]:
    """Express baseline SonarQube issues as findings, so every configuration has one target."""
    by_path: dict[str, list[Finding]] = defaultdict(list)
    sources: dict[str, str] = {}
    for issue in issues:
        if issue.path not in sources:
            sources[issue.path] = (project_dir / issue.path).read_text(
                encoding="utf-8", errors="replace"
            )
        by_path[issue.path].append(
            Finding(
                "sonarqube",
                issue.rule,
                issue.message,
                issue.path,
                issue.line,
                severity=issue.severity or "MAJOR",
                symbol=locate_symbol(sources[issue.path], issue.line),
            )
        )
    return dict(by_path)


@dataclass
class RunContext:
    subject: SubjectProject
    configuration: str
    run_index: int
    project_dir: Path
    target_files: list[str]
    baseline_issues: list[SonarIssue]
    model: object
    ranker: object
    routing_threshold: float
    run_tests: bool


def execute_pipeline(context: RunContext, tracker: ModelCallTracker) -> dict:
    findings = sonar_findings_for(context.project_dir, context.baseline_issues)
    options = PIPELINE_OPTIONS[context.configuration]
    run = ProjectRepairRun(
        project_dir=context.project_dir,
        model=context.model,
        ranker=context.ranker if options.use_router else rank_without_model,
        options=RepairOptions(
            use_retrieval=options.use_retrieval,
            use_router=options.use_router,
            use_verification=options.use_verification,
            priority_threshold=context.routing_threshold,
        ),
        test_runner=(
            test_runner_for(context.subject, context.project_dir) if context.run_tests else None
        ),
        tracker=tracker,
        extra_findings=lambda path: findings.get(path, []),
        file_filter=context.target_files,
    )
    outcomes = run.run()
    statuses: dict[str, int] = defaultdict(int)
    for outcome in outcomes:
        statuses[outcome.status] += 1
    return {
        "file_statuses": dict(statuses),
        "attempts": sum(item.attempts for item in outcomes),
        "rejection_stages": [stage for item in outcomes for stage in item.rejection_stages],
        "outcomes": [item.to_dict() for item in outcomes],
    }


def execute_single_shot(context: RunContext, tracker: ModelCallTracker) -> dict:
    findings = sonar_findings_for(context.project_dir, context.baseline_issues)

    def complete(prompt: str) -> str:
        return complete_prompt(context.model, prompt, tracker)

    statuses = {"functions_attempted": 0, "functions_replaced": 0, "unusable_responses": 0}
    for relative in context.target_files:
        outcome = repair_file_single_shot(
            context.project_dir / relative, relative, findings.get(relative, []), complete
        )
        statuses["functions_attempted"] += outcome.functions_attempted
        statuses["functions_replaced"] += outcome.functions_replaced
        statuses["unusable_responses"] += outcome.unusable_responses
    return {"file_statuses": statuses, "attempts": statuses["functions_attempted"]}


def _complexity(project_dir: Path, files: list[str]) -> int:
    total = 0
    for relative in files:
        path = project_dir / relative
        if path.exists():
            total += cyclomatic_complexity_total(path.read_text(encoding="utf-8", errors="replace"))
    return total


def run_single_configuration(context: RunContext, client: SonarQubeClient) -> dict:
    subject = context.subject
    tracker = ModelCallTracker(
        namespace=f"rq3-{subject.name}-{context.configuration}-{context.run_index}",
        pacer=RequestPacer(10),
    )
    baseline_complexity = _complexity(subject.source_dir, context.target_files)

    started = time.monotonic()
    executor = execute_single_shot if context.configuration == SINGLE_SHOT else execute_pipeline
    details = executor(context, tracker)
    tool_seconds = time.monotonic() - started

    key = f"run-{subject.name}-{context.configuration}-{context.run_index}"
    client.scan(key, context.project_dir)
    after_issues = parse_sonar_issues(client.fetch_issues(key), key)
    client.delete_project(key)

    targets = set(context.target_files)
    before_in_targets = [item for item in context.baseline_issues if item.path in targets]
    after_in_targets = [item for item in after_issues if item.path in targets]
    before_functions = rules_by_function(subject.source_dir, before_in_targets)
    after_functions = rules_by_function(context.project_dir, after_in_targets)
    verdicts = judge_functions(before_functions, after_functions, context.project_dir)

    filtered_before = {
        key_: rules - RULES_EXCLUDED_IN_SENSITIVITY
        for key_, rules in before_functions.items()
        if not rules & RULES_EXCLUDED_IN_SENSITIVITY
    }
    filtered_verdicts = judge_functions(filtered_before, after_functions, context.project_dir)

    result = {
        "project": subject.name,
        "configuration": context.configuration,
        "run": context.run_index,
        **compute_rates(verdicts).to_dict(),
        "excluding_s1192_s930": compute_rates(filtered_verdicts).to_dict(),
        "resolved_functions": sum(item.resolved for item in verdicts),
        "issues_before": len(before_in_targets),
        "issues_after": len(after_in_targets),
        "issue_reduction_percent": issue_reduction_percent(
            len(before_in_targets), len(after_in_targets)
        ),
        "complexity_before": baseline_complexity,
        "complexity_after": _complexity(context.project_dir, context.target_files),
        "llm_calls": tracker.usage.calls,
        "prompt_tokens": tracker.usage.prompt_tokens,
        "completion_tokens": tracker.usage.completion_tokens,
        "llm_seconds": round(tracker.usage.seconds, 2),
        "tool_seconds": round(tool_seconds, 2),
        "verdicts": [item.__dict__ for item in verdicts],
        **details,
    }
    if context.run_tests:
        runner = test_runner_for(subject, context.project_dir)
        baseline = test_runner_for(subject).run()
        current = runner.run()
        result.update(
            tests_before_passed=len(baseline.passed),
            tests_after_passed=len(current.passed),
            tests_newly_failing=len(new_failures(baseline, current)),
            test_pass_rate_after=current.pass_rate,
        )
    return result


def result_path(project: str, configuration: str, run_index: int) -> Path:
    return OUTPUT_DIR / "runs" / f"{project}__{configuration}__run{run_index}.json"


def run_project(
    subject: SubjectProject,
    model: object,
    ranker: object,
    client: SonarQubeClient,
    files_per_project: int,
    runs: int,
    seed: int,
    routed_fraction: float,
    run_tests: bool,
    configurations: list[str] | None = None,
) -> None:
    baseline = baseline_scan(subject, client)
    targets = sample_target_files(subject, baseline, files_per_project, seed)
    target_set = set(targets)
    target_issues = [item for item in baseline if item.path in target_set]
    threshold = routing_threshold_for(subject, targets, target_issues, ranker, routed_fraction)

    for configuration in configurations or CONFIGURATIONS:
        for run_index in range(runs):
            path = result_path(subject.name, configuration, run_index)
            if path.exists():
                continue
            project_dir = RUNS_DIR / subject.name / f"{configuration}-{run_index}"
            fresh_copy(subject, project_dir)
            context = RunContext(
                subject,
                configuration,
                run_index,
                project_dir,
                targets,
                target_issues,
                model,
                ranker,
                threshold,
                run_tests,
            )
            result = run_single_configuration(context, client)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
            _remove_tree(project_dir)
            print(
                f"{subject.name} {configuration} run {run_index}: "
                f"SRSR {result['srsr']:.1f} OIRR {result['oirr']:.1f} SSR {result['ssr']:.1f} "
                f"calls {result['llm_calls']}",
                flush=True,
            )


def routing_threshold_for(
    subject: SubjectProject,
    targets: list[str],
    issues: list[SonarIssue],
    ranker: object,
    routed_fraction: float,
) -> float:
    """Convert the routed fraction into this project's own score cut-off.

    Scores are not comparable across projects, so a global threshold would send almost
    everything from one project and nothing from another.
    """
    if ranker is rank_without_model:
        return 0.0
    findings = sonar_findings_for(subject.source_dir, issues)
    scores: list[float] = []
    for relative in targets:
        file_findings = findings.get(relative, [])
        if file_findings:
            ranked = ranker(subject.source_dir / relative, file_findings)
            scores.extend(item.priority for item in ranked)
    return float(np.quantile(scores, 1 - routed_fraction)) if scores else 0.0


def load_results() -> pd.DataFrame:
    rows = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((OUTPUT_DIR / "runs").glob("*.json"))
    ]
    return pd.DataFrame(rows)


def summarise_rq3(results: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Means per configuration, tests against the full pipeline, and the RQ4 cost table."""
    metrics = ["srsr", "oirr", "ssr", "issue_reduction_percent"]
    summary = results.groupby("configuration")[metrics].agg(["mean", "std"]).round(2)

    comparisons = []
    full = results[results["configuration"] == FULL_PIPELINE]
    others = [item for item in results["configuration"].unique() if item != FULL_PIPELINE]
    for configuration, metric in ((c, m) for c in others for m in metrics):
        other = results[results["configuration"] == configuration]
        outcome = wilcoxon_rank_sum(full[metric].tolist(), other[metric].tolist())
        comparisons.append({"against": configuration, "metric": metric, **outcome.to_dict()})
    comparison_table = pd.DataFrame(comparisons)
    if len(comparison_table):
        comparison_table["p_value_holm"] = holm_adjust(comparison_table["p_value"].tolist())

    return {
        "summary": summary,
        "comparisons": comparison_table,
        "routing_cost": routing_cost_table(results),
    }


def routing_cost_table(results: pd.DataFrame) -> pd.DataFrame:
    """RQ4: cost per resolved function routed and unrouted, each saving paired with recall."""
    rows = []
    pairs = {
        "routed": results[results["configuration"] == FULL_PIPELINE],
        "unrouted": results[results["configuration"] == "without_router"],
    }
    for name, frame in pairs.items():
        resolved = frame["resolved_functions"].sum()
        tokens = (frame["prompt_tokens"] + frame["completion_tokens"]).sum()
        rows.append(
            {
                "configuration": name,
                "runs": len(frame),
                "resolved_functions": int(resolved),
                "llm_calls": int(frame["llm_calls"].sum()),
                "total_tokens": int(tokens),
                "tool_seconds": float(frame["tool_seconds"].sum()),
                "calls_per_resolved": frame["llm_calls"].sum() / max(resolved, 1),
                "tokens_per_resolved": tokens / max(resolved, 1),
                "seconds_per_resolved": frame["tool_seconds"].sum() / max(resolved, 1),
            }
        )
    table = pd.DataFrame(rows)
    if len(table) == 2 and table["resolved_functions"].iloc[1] > 0:
        unrouted = table.iloc[1]
        routed = table.iloc[0]
        table["llm_call_saving"] = 1 - routed["llm_calls"] / max(unrouted["llm_calls"], 1)
        table["token_saving"] = 1 - routed["total_tokens"] / max(unrouted["total_tokens"], 1)
        table["recall_against_auditing_everything"] = (
            routed["resolved_functions"] / unrouted["resolved_functions"]
        )
    return table


__all__ = ["CONFIGURATIONS", "load_results", "run_project", "summarise_rq3"]
