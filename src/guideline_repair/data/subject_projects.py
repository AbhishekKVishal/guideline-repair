"""Check out subject projects at their last dataset release, each with its own environment."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from guideline_repair.data.git_snapshots import clone_bare
from guideline_repair.paths import CONFIG_DIR, INTERIM_DATA_DIR, SUBJECT_REPOS_DIR, WORKSPACE_DIR
from guideline_repair.repair.test_runner import PytestRunner, TestRunResult

MIRRORS_DIR = WORKSPACE_DIR / "mirrors"
DUMP_TABLES_DIR = INTERIM_DATA_DIR / "dump_tables"
PIP_INSTALL_TIMEOUT_SECONDS = 1200


@dataclass(frozen=True)
class SubjectProject:
    name: str
    url: str
    install: tuple[str, ...]
    test_arguments: tuple[str, ...]
    source_roots: tuple[str, ...]

    @property
    def mirror_dir(self) -> Path:
        return MIRRORS_DIR / f"{self.name}.git"

    @property
    def root_dir(self) -> Path:
        return SUBJECT_REPOS_DIR / self.name

    @property
    def source_dir(self) -> Path:
        return self.root_dir / "source"

    @property
    def environment_dir(self) -> Path:
        return self.root_dir / "environment"

    @property
    def python_executable(self) -> Path:
        return self.environment_dir / "Scripts" / "python.exe"


def load_subjects(config_path: Path = CONFIG_DIR / "subject_projects.yaml") -> dict[str, SubjectProject]:
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return {
        name: SubjectProject(
            name=name,
            url=item["url"],
            install=tuple(item["install"]),
            test_arguments=tuple(item["test_arguments"]),
            source_roots=tuple(item["source_roots"]),
        )
        for name, item in payload["candidates"].items()
    }


def release_timeline(project: str, tables_dir: Path = DUMP_TABLES_DIR) -> pd.DataFrame:
    """Successfully analysed stable releases of a project, oldest first."""
    repositories = pd.read_parquet(tables_dir / "repositories.parquet")
    matches = repositories[repositories["name"] == project]
    if matches.empty:
        raise KeyError(f"Project {project} is not in the dataset")
    repository_id = matches["id"].iloc[0]
    analyses = pd.read_parquet(tables_dir / "sq_analysis.parquet")
    analyses = analyses[
        (analyses["repository_id"] == repository_id)
        & (analyses["status"] == "SUCCESS")
        & analyses["release_id"].notna()
    ]
    releases = pd.read_parquet(tables_dir / "release.parquet")
    timeline = analyses.merge(
        releases[["id", "tag_name", "published_at", "prerelease", "draft"]],
        left_on="release_id",
        right_on="id",
        suffixes=("", "_release"),
    )
    timeline = timeline[(timeline["prerelease"] == "f") & (timeline["draft"] == "f")]
    timeline = timeline.assign(
        published=pd.to_datetime(timeline["published_at"], utc=True)
    ).sort_values("published")
    return timeline.drop_duplicates("release_id", keep="last").reset_index(drop=True)


def _run(command: list[str], cwd: Path | None = None, timeout: int | None = None) -> None:
    # Skip Git LFS: some projects keep docs assets there that no longer resolve on the remote.
    environment = {**os.environ, "PIP_DISABLE_PIP_VERSION_CHECK": "1", "GIT_LFS_SKIP_SMUDGE": "1"}
    subprocess.run(command, cwd=cwd, check=True, timeout=timeout, env=environment)


def checkout_last_release(subject: SubjectProject) -> str:
    """Clone a working copy pinned to the project's final dataset release."""
    last = release_timeline(subject.name).iloc[-1]
    clone_bare(subject.url, subject.mirror_dir)
    if not subject.source_dir.exists():
        subject.root_dir.mkdir(parents=True, exist_ok=True)
        _run(["git", "clone", "--quiet", str(subject.mirror_dir), str(subject.source_dir)])
    _run(["git", "checkout", "--quiet", "--force", last["commit_sha"]], cwd=subject.source_dir)
    return str(last["tag_name"])


def build_environment(subject: SubjectProject, interpreter: str = sys.executable) -> None:
    if not subject.python_executable.exists():
        _run([interpreter, "-m", "venv", str(subject.environment_dir)])
    _run(
        [str(subject.python_executable), "-m", "pip", "install", "--quiet", *subject.install],
        cwd=subject.source_dir,
        timeout=PIP_INSTALL_TIMEOUT_SECONDS,
    )


def test_runner_for(subject: SubjectProject, project_dir: Path | None = None) -> PytestRunner:
    return PytestRunner(
        subject.python_executable, project_dir or subject.source_dir, subject.test_arguments
    )


def run_baseline_tests(subject: SubjectProject) -> TestRunResult:
    return test_runner_for(subject).run()


def remove_subject(subject: SubjectProject) -> None:
    shutil.rmtree(subject.root_dir, ignore_errors=True)
