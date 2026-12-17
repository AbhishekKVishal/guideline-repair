"""Build the labelled dataset: per-project mining, then a stratified function-level sample."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.dataset as ds

from guideline_repair.data.git_snapshots import SnapshotReader, clone_bare
from guideline_repair.data.issue_survival import (
    SnapshotBuilder,
    build_finding_rows,
    label_snapshots,
    sample_one_per_lineage,
)
from guideline_repair.data.subject_projects import (
    DUMP_TABLES_DIR,
    SubjectProject,
    load_subjects,
    release_timeline,
)
from guideline_repair.paths import INTERIM_DATA_DIR, PROCESSED_DATA_DIR, RESULTS_DIR

SURVIVAL_DIR = INTERIM_DATA_DIR / "survival_by_project"
ISSUES_DIR = INTERIM_DATA_DIR / "issues_by_project"
FINDING_RECORDS_PATH = PROCESSED_DATA_DIR / "finding_records.parquet"
TARGET_FUNCTION_RECORDS = 6000
RANDOM_SEED = 20261107

_ISSUE_COLUMNS = [
    "sq_analysis_id",
    "component",
    "line",
    "rule",
    "severity",
    "type",
    "message",
    "effort",
    "status",
]


def extract_project_issues(names: Sequence[str]) -> None:
    """Split the 52M-row issue table into per-project files in a single scan.

    Only ``OPEN`` rows are kept. In this dataset each analysis also lists ``CLOSED`` rows,
    which are issues already fixed by then and have no line number, so counting them would
    report fixed issues as still present.
    """
    timelines = {name: release_timeline(name) for name in names}
    wanted = {
        name: timeline for name, timeline in timelines.items()
        if not (ISSUES_DIR / f"{name}.parquet").exists()
    }
    if not wanted:
        return
    project_by_analysis = {
        str(analysis): name
        for name, timeline in wanted.items()
        for analysis in timeline["id"]
    }
    dataset = ds.dataset(DUMP_TABLES_DIR / "sq_issue.parquet")
    expression = (pc.field("status") == "OPEN") & pc.field("sq_analysis_id").isin(
        list(project_by_analysis)
    )
    frame = dataset.to_table(columns=_ISSUE_COLUMNS, filter=expression).to_pandas()
    frame = frame[frame["rule"].str.startswith("python:") & frame["line"].notna()]
    frame["project"] = frame["sq_analysis_id"].map(project_by_analysis)
    ISSUES_DIR.mkdir(parents=True, exist_ok=True)
    for name, group in frame.groupby("project"):
        group.drop(columns=["project", "status"]).to_parquet(ISSUES_DIR / f"{name}.parquet")


def mine_project(subject: SubjectProject) -> dict:
    """Mine one project; returns the funnel counts and writes its finding rows."""
    target = SURVIVAL_DIR / f"{subject.name}.parquet"
    timeline = release_timeline(subject.name)
    issues = pd.read_parquet(ISSUES_DIR / f"{subject.name}.parquet")
    by_analysis = dict(tuple(issues.groupby("sq_analysis_id")))
    clone_bare(subject.url, subject.mirror_dir)

    snapshots = []
    blobs_by_commit: dict[str, dict[str, str]] = {}
    missing_commits = 0
    with SnapshotReader(subject.mirror_dir) as reader:
        builder = SnapshotBuilder(reader)
        for index, release in enumerate(timeline.itertuples(index=False)):
            rows = by_analysis.get(str(release.id))
            if rows is None:
                continue
            built = builder.build(index, release.tag_name, release.commit_sha, rows)
            if built is None:
                missing_commits += 1
                continue
            snapshot, python_files = built
            snapshots.append(snapshot)
            blobs_by_commit[release.commit_sha] = python_files

        labelled = label_snapshots(snapshots)
        sampled = sample_one_per_lineage(labelled, seed=RANDOM_SEED)
        rows = build_finding_rows(subject.name, sampled, builder, blobs_by_commit)

    frame = pd.DataFrame(rows)
    SURVIVAL_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(target)
    return {
        "project": subject.name,
        "releases_in_dataset": len(timeline),
        "releases_used": len(snapshots),
        "releases_censored": min(3, len(snapshots)),
        "commits_missing_from_mirror": missing_commits,
        "issue_observations": len(labelled),
        "issue_lineages": len(sampled),
        "function_level_findings": len(frame),
        "functions": int(frame.groupby(["file_path", "symbol", "commit"]).ngroups) if len(frame) else 0,
        "positive_rate": round(float(frame["label"].mean()), 4) if len(frame) else None,
        "disappearance_kinds": frame["disappearance_kind"].value_counts().to_dict() if len(frame) else {},
    }


def stratified_function_sample(
    findings: pd.DataFrame,
    target_functions: int = TARGET_FUNCTION_RECORDS,
    seed: int = RANDOM_SEED,
) -> pd.DataFrame:
    """Sample whole functions, equal per project where possible, proportional by rule.

    A record is a function with all its issues, so sampling happens on functions and every
    finding of a chosen function is kept. Projects with too few functions contribute all of
    theirs, and their unused quota is shared among the rest.
    """
    functions = findings.assign(
        function_id=findings["project"]
        + "|"
        + findings["commit"]
        + "|"
        + findings["file_path"]
        + "|"
        + findings["symbol"]
    )
    primary = (
        functions.groupby("function_id")["rule"]
        .agg(lambda rules: rules.value_counts().index[0])
        .rename("primary_rule")
    )
    table = (
        functions[["function_id", "project"]]
        .drop_duplicates("function_id")
        .merge(primary, left_on="function_id", right_index=True)
    )

    sizes = table.groupby("project").size().sort_values()
    remaining_target = target_functions
    remaining_projects = len(sizes)
    quotas: dict[str, int] = {}
    for project, size in sizes.items():
        share = remaining_target // remaining_projects
        quotas[project] = min(int(size), share)
        remaining_target -= quotas[project]
        remaining_projects -= 1

    chosen: list[pd.DataFrame] = []
    for project, quota in quotas.items():
        pool = table[table["project"] == project]
        fraction = quota / len(pool)
        sample = pool.groupby("primary_rule", group_keys=False).sample(frac=fraction, random_state=seed)
        shortfall = quota - len(sample)
        if shortfall > 0:
            rest = pool.drop(sample.index)
            sample = pd.concat([sample, rest.sample(n=min(shortfall, len(rest)), random_state=seed)])
        chosen.append(sample)
    selected = pd.concat(chosen)["function_id"]
    return functions[functions["function_id"].isin(selected)].reset_index(drop=True)


def build_dataset(project_names: Sequence[str]) -> pd.DataFrame:
    subjects = load_subjects()
    extract_project_issues(project_names)
    funnel = [mine_project(subjects[name]) for name in project_names]
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "label_mining_funnel.json").write_text(
        json.dumps(funnel, indent=2), encoding="utf-8"
    )
    findings = pd.concat(
        [pd.read_parquet(SURVIVAL_DIR / f"{name}.parquet") for name in project_names],
        ignore_index=True,
    )
    records = stratified_function_sample(findings)
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    records.to_parquet(FINDING_RECORDS_PATH)
    return records


def load_finding_records(path: Path = FINDING_RECORDS_PATH) -> pd.DataFrame:
    return pd.read_parquet(path)
