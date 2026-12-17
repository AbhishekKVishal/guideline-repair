"""Function-level Python examples labelled with the guideline rules SonarQube found in them.

Source: the Python Software Quality Dataset. For each sampled release of a subject project,
every function in every Python file becomes one example, labelled with the set of rules the
dataset recorded on lines inside it (``rules``), and with the rule checker's findings on the
same lines (``checked_rules``). ``label_cleaning`` decides how the two are combined.

Needs v1's extracted dump tables, per-project issue files and bare mirrors, which v1's
``scripts/build_survival_dataset.py`` creates.
"""

from __future__ import annotations

import ast
import hashlib
import warnings
from collections import defaultdict
from collections.abc import Sequence

import numpy as np
import pandas as pd

from guideline_repair.analysis.python_symbols import collect_function_spans
from guideline_repair.data.git_snapshots import SnapshotReader
from guideline_repair.data.subject_projects import load_subjects, release_timeline
from guideline_repair.data.survival_dataset import ISSUES_DIR

from hybrid_repair.analysis.code_units import PYTHON
from hybrid_repair.analysis.python_rule_checks import check_source


def source_hash(source: str) -> str:
    """Identity of a function's text, ignoring trailing whitespace."""
    normalised = "\n".join(line.rstrip() for line in source.strip().splitlines())
    return hashlib.sha1(normalised.encode("utf-8")).hexdigest()


def select_releases(timeline: pd.DataFrame, count: int) -> pd.DataFrame:
    """Evenly spaced releases, always including the newest."""
    if len(timeline) <= count:
        return timeline
    positions = np.unique(np.linspace(0, len(timeline) - 1, count).round().astype(int))
    return timeline.iloc[positions]


def label_file_functions(
    source: str,
    issue_lines: Sequence[tuple[int, str]],
    min_lines: int,
    max_lines: int,
    checked_lines: Sequence[tuple[int, str]] | None = None,
) -> list[dict]:
    """One row per function, labelled with every rule whose line falls inside it.

    A line inside a nested function also lies inside its enclosing function, so the rule is
    on both: the violation is present in both texts, which is what the detector sees.
    ``checked_lines``, when given, are the rule checker's findings for the same file; they
    become the row's ``checked_rules``.
    """
    try:
        # Old releases contain escape sequences that newer Pythons warn about; harmless here.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    lines = source.splitlines()
    rows = []
    for span in collect_function_spans(tree):
        length = span.end_line - span.start_line + 1
        if not min_lines <= length <= max_lines:
            continue
        row = {
            "function": span.qualified_name,
            "start_line": span.start_line,
            "source": "\n".join(lines[span.start_line - 1 : span.end_line]),
            "rules": _rules_within(issue_lines, span.start_line, span.end_line),
        }
        if checked_lines is not None:
            row["checked_rules"] = _rules_within(checked_lines, span.start_line, span.end_line)
        rows.append(row)
    return rows


def _rules_within(issue_lines: Sequence[tuple[int, str]], start: int, end: int) -> list[str]:
    return sorted({rule for line, rule in issue_lines if start <= line <= end})


def checker_lines(source: str) -> list[tuple[int, str]]:
    return [(finding.line, finding.rule) for finding in check_source(source)]


def build_project_rows(
    project: str, releases_per_project: int, min_lines: int, max_lines: int
) -> list[dict]:
    """Label every function at the sampled releases; newest release first, so a function
    unchanged across releases keeps the labels from the most recent analysis."""
    subject = load_subjects()[project]
    timeline = select_releases(release_timeline(project), releases_per_project)
    issues = pd.read_parquet(ISSUES_DIR / f"{project}.parquet")
    issues_by_analysis = dict(tuple(issues.groupby("sq_analysis_id")))

    rows: list[dict] = []
    seen: set[str] = set()
    with SnapshotReader(subject.mirror_dir) as reader:
        for release in timeline.iloc[::-1].itertuples(index=False):
            analysis = issues_by_analysis.get(str(release.id))
            files = reader.list_files(release.commit_sha)
            if analysis is None or not files:
                continue
            by_file: dict[str, list[tuple[int, str]]] = defaultdict(list)
            for item in analysis.itertuples(index=False):
                component = str(item.component)
                path = component.split(":", 1)[1] if ":" in component else component
                by_file[path].append((int(item.line), str(item.rule)))
            for path, blob in files.items():
                if not path.endswith(".py"):
                    continue
                source = reader.read_blob(blob)
                file_rows = label_file_functions(
                    source, by_file.get(path, []), min_lines, max_lines, checker_lines(source)
                )
                for row in file_rows:
                    key = source_hash(row["source"])
                    if key in seen:
                        continue
                    seen.add(key)
                    rows.append(
                        {
                            "language": PYTHON,
                            "origin": "dataset",
                            "project": project,
                            "release": release.tag_name,
                            "file_path": path,
                            **row,
                        }
                    )
    return rows


def build_python_corpus(settings: dict) -> pd.DataFrame:
    corpus_settings = settings["python_corpus"]
    rows: list[dict] = []
    for project in corpus_settings["projects"]:
        project_rows = build_project_rows(
            project,
            corpus_settings["releases_per_project"],
            corpus_settings["min_function_lines"],
            corpus_settings["max_function_lines"],
        )
        print(f"{project}: {len(project_rows)} distinct functions", flush=True)
        rows.extend(project_rows)
    frame = pd.DataFrame(rows)
    # A function copied verbatim between projects would otherwise sit on both sides of a split.
    frame = frame.assign(_hash=frame["source"].map(source_hash))
    frame = frame.drop_duplicates("_hash").drop(columns="_hash").reset_index(drop=True)

    test = set(corpus_settings["test_projects"])
    validation = set(corpus_settings["validation_projects"])
    frame["split"] = np.where(
        frame["project"].isin(test),
        "test",
        np.where(frame["project"].isin(validation), "validation", "train"),
    )
    return frame
