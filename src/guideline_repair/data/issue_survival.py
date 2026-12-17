"""Mine issue-survival labels: did developers act on a finding within three releases?

An issue instance is matched across consecutive releases on (rule, file, enclosing symbol)
rather than on line number, and labelled by whether it disappeared within the next three
releases. The final three releases are censored because their outcome cannot be observed.
"""

from __future__ import annotations

import ast
import random
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from enum import StrEnum

import pandas as pd

from guideline_repair.analysis.python_symbols import FunctionSpan, SymbolLocator
from guideline_repair.data.git_snapshots import SnapshotReader
from guideline_repair.domain import MODULE_SYMBOL
from guideline_repair.features.python_function_features import compute_function_metrics, text_channels

SURVIVAL_WINDOW = 3


class DisappearanceKind(StrEnum):
    """Why an issue vanished. The proposal's threat: a label can conflate fix and deletion."""

    SURVIVED = "survived"
    FIXED_IN_PLACE = "fixed_in_place"
    FUNCTION_REMOVED = "function_removed"
    FILE_REMOVED = "file_removed"


InstanceKey = tuple[str, str, str, int]


@dataclass(frozen=True)
class ObservedIssue:
    """One issue at one release, located in its enclosing function."""

    rule: str
    file_path: str
    symbol: str
    occurrence: int
    line: int
    severity: str
    issue_type: str
    message: str
    effort: str
    # Identity of the file across renames; defaults to its path when nothing was renamed.
    file_identity: str = ""

    @property
    def key(self) -> InstanceKey:
        return (self.rule, self.file_identity or self.file_path, self.symbol, self.occurrence)


@dataclass(frozen=True)
class ReleaseSnapshot:
    """Located issues plus enough structure to explain a later disappearance."""

    release_index: int
    tag: str
    commit: str
    issues: tuple[ObservedIssue, ...]
    files: frozenset[str]
    symbols: frozenset[tuple[str, str]]

    @property
    def keys(self) -> frozenset[InstanceKey]:
        return frozenset(item.key for item in self.issues)


@dataclass(frozen=True)
class LabelledIssue:
    issue: ObservedIssue
    release_index: int
    tag: str
    commit: str
    label: int
    kind: DisappearanceKind
    lineage: int


def assign_occurrences(rows: Iterable[dict]) -> list[ObservedIssue]:
    """Number repeated (rule, file, symbol) issues by line, so a release is a multiset.

    With three identical findings in a function, removing one leaves occurrences 0 and 1
    matched and occurrence 2 labelled as disappeared. Which of the three "went away" is
    not knowable from the data, so the choice is by line order.
    """
    counters: dict[tuple[str, str, str], int] = defaultdict(int)
    located: list[ObservedIssue] = []
    for row in sorted(rows, key=lambda item: (item["file_path"], item["line"], item["rule"])):
        group = (row["rule"], row.get("file_identity") or row["file_path"], row["symbol"])
        located.append(ObservedIssue(occurrence=counters[group], **row))
        counters[group] += 1
    return located


def classify_disappearance(
    key: InstanceKey, later: ReleaseSnapshot
) -> DisappearanceKind:
    """Explain an absence: file deleted, function deleted, or finding gone from live code."""
    _, file_path, symbol, _ = key
    if file_path not in later.files:
        return DisappearanceKind.FILE_REMOVED
    if symbol != MODULE_SYMBOL and (file_path, symbol) not in later.symbols:
        return DisappearanceKind.FUNCTION_REMOVED
    return DisappearanceKind.FIXED_IN_PLACE


def label_snapshots(
    snapshots: Sequence[ReleaseSnapshot], window: int = SURVIVAL_WINDOW
) -> list[LabelledIssue]:
    """Label each issue at each uncensored release, and group observations into lineages."""
    labelled: list[LabelledIssue] = []
    active_lineage: dict[InstanceKey, int] = {}
    next_lineage = 0
    for index, snapshot in enumerate(snapshots):
        current_keys = snapshot.keys
        active_lineage = {
            key: lineage for key, lineage in active_lineage.items() if key in current_keys
        }
        for issue in snapshot.issues:
            if issue.key not in active_lineage:
                active_lineage[issue.key] = next_lineage
                next_lineage += 1
            if index + window >= len(snapshots):
                continue  # Censored: the full window is not observable.
            kind = DisappearanceKind.SURVIVED
            for later in snapshots[index + 1 : index + 1 + window]:
                if issue.key not in later.keys:
                    kind = classify_disappearance(issue.key, later)
                    break
            labelled.append(
                LabelledIssue(
                    issue,
                    snapshot.release_index,
                    snapshot.tag,
                    snapshot.commit,
                    int(kind is not DisappearanceKind.SURVIVED),
                    kind,
                    active_lineage[issue.key],
                )
            )
    return labelled


def sample_one_per_lineage(labelled: Sequence[LabelledIssue], seed: int = 0) -> list[LabelledIssue]:
    """Keep one random observation of each lineage.

    A long-lived issue otherwise appears once per release with identical code and nearly
    identical labels, which inflates the sample without adding independent evidence.
    """
    groups: dict[int, list[LabelledIssue]] = defaultdict(list)
    for item in labelled:
        groups[item.lineage].append(item)
    generator = random.Random(seed)
    return [generator.choice(groups[lineage]) for lineage in sorted(groups)]


@dataclass
class ParsedFile:
    """Parsed view of one blob; files recur across releases, so these are cached by blob."""

    locator: SymbolLocator | None
    source_lines: list[str]
    symbols: frozenset[str]
    class_methods: frozenset[str]


def parse_blob(source: str) -> ParsedFile:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return ParsedFile(None, [], frozenset(), frozenset())
    locator = SymbolLocator(tree)
    methods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            methods.update(
                item.name
                for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
            )
    return ParsedFile(
        locator,
        source.splitlines(),
        frozenset(span.qualified_name for span in locator.spans),
        frozenset(methods),
    )


def span_source(parsed: ParsedFile, span: FunctionSpan) -> str:
    return "\n".join(parsed.source_lines[span.start_line - 1 : span.end_line])


class FileIdentityTracker:
    """Follow files through renames, so moving a file does not look like fixing its issues.

    Without this, a project adopting a ``src/`` layout appears to resolve every issue in
    the moved files at once. A file's identity is the first path it was seen under.
    """

    def __init__(self) -> None:
        self._identity_by_path: dict[str, str] = {}

    def advance(self, renames: dict[str, str]) -> None:
        """Apply the renames from the previous release to this one."""
        carried = {
            new: self._identity_by_path.get(old, old) for old, new in renames.items()
        }
        for old in renames:
            self._identity_by_path.pop(old, None)
        self._identity_by_path.update(carried)

    def identity(self, path: str) -> str:
        return self._identity_by_path.get(path, path)


class SnapshotBuilder:
    """Turn a repository's per-release issue rows into located snapshots."""

    def __init__(self, reader: SnapshotReader) -> None:
        self.reader = reader
        self.identities = FileIdentityTracker()
        self._previous_commit: str | None = None
        self._parsed: dict[str, ParsedFile] = {}

    def parsed_blob(self, blob_id: str) -> ParsedFile:
        cached = self._parsed.get(blob_id)
        if cached is None:
            cached = parse_blob(self.reader.read_blob(blob_id))
            self._parsed[blob_id] = cached
        return cached

    def build(
        self, release_index: int, tag: str, commit: str, rows: pd.DataFrame
    ) -> tuple[ReleaseSnapshot, dict[str, str]] | None:
        files = self.reader.list_files(commit)
        if not files:
            return None
        if self._previous_commit is not None:
            self.identities.advance(self.reader.renames_between(self._previous_commit, commit))
        self._previous_commit = commit
        python_files = {path: blob for path, blob in files.items() if path.endswith(".py")}
        located_rows: list[dict] = []
        for row in rows.itertuples(index=False):
            component = str(row.component)
            file_path = component.split(":", 1)[1] if ":" in component else component
            blob = python_files.get(file_path)
            if blob is None or pd.isna(row.line):
                continue
            parsed = self.parsed_blob(blob)
            if parsed.locator is None:
                continue
            located_rows.append(
                {
                    "rule": row.rule,
                    "file_path": file_path,
                    "file_identity": self.identities.identity(file_path),
                    "symbol": parsed.locator.symbol_at(int(row.line)),
                    "line": int(row.line),
                    "severity": row.severity or "",
                    "issue_type": row.type or "",
                    "message": row.message or "",
                    "effort": row.effort or "",
                }
            )
        # Symbols must cover every Python file, not just files with issues, so that a
        # function is only called "removed" when it really is gone.
        symbols: set[tuple[str, str]] = set()
        issue_files = {item["file_path"] for item in located_rows}
        for path in issue_files:
            identity = self.identities.identity(path)
            symbols.update(
                (identity, name) for name in self.parsed_blob(python_files[path]).symbols
            )
        snapshot = ReleaseSnapshot(
            release_index,
            tag,
            commit,
            tuple(assign_occurrences(located_rows)),
            frozenset(self.identities.identity(path) for path in python_files),
            frozenset(symbols),
        )
        return snapshot, python_files


def build_finding_rows(
    project: str,
    sampled: Sequence[LabelledIssue],
    builder: SnapshotBuilder,
    blobs_by_commit: dict[str, dict[str, str]],
) -> list[dict]:
    """Attach function source, metrics and text channels to each function-level issue."""
    rows: list[dict] = []
    for item in sampled:
        issue = item.issue
        if issue.symbol == MODULE_SYMBOL:
            continue  # The unit of analysis is a function-level record.
        blob = blobs_by_commit.get(item.commit, {}).get(issue.file_path)
        if blob is None:
            continue
        parsed = builder.parsed_blob(blob)
        span = parsed.locator.span_at(issue.line) if parsed.locator else None
        if span is None:
            continue
        source = span_source(parsed, span)
        metrics = compute_function_metrics(
            span.node, source, is_method=span.node.name in parsed.class_methods
        )
        identifiers, comments = text_channels(span.node, source)
        rows.append(
            {
                "project": project,
                **asdict(issue),
                "release_index": item.release_index,
                "release_tag": item.tag,
                "commit": item.commit,
                "label": item.label,
                "disappearance_kind": item.kind.value,
                "lineage": item.lineage,
                "function_source": source,
                "file_line_count": len(parsed.source_lines),
                "file_function_count": len(parsed.symbols),
                "identifier_text": identifiers,
                "comment_text": comments,
                **metrics.to_dict(),
            }
        )
    return rows
