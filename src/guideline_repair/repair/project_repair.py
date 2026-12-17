"""Walk a project file by file: analyse, rank, repair, verify, replace, re-analyse."""

from __future__ import annotations

import fnmatch
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from google.adk.models import BaseLlm

from guideline_repair.agents.repair_loop import MAX_ATTEMPTS, RepairRequest, run_repair_loop
from guideline_repair.analysis.composite import analyse_file, detect_language
from guideline_repair.domain import (
    FileRepairOutcome,
    Finding,
    LlmUsage,
    RankedFinding,
    compare_findings,
)
from guideline_repair.knowledge.rule_retriever import (
    GuidelineRetriever,
    default_retriever,
    format_guidelines,
)
from guideline_repair.llm.usage_tracking import ModelCallTracker
from guideline_repair.repair.git_workspace import GitWorkspace
from guideline_repair.repair.patch_verifier import PatchVerifier, write_atomically
from guideline_repair.repair.test_runner import PytestRunner

DEFAULT_EXCLUDES = (
    ".git/*",
    ".venv/*",
    "venv/*",
    "node_modules/*",
    "build/*",
    "dist/*",
    "*/migrations/*",
    "*.min.js",
    ".scannerwork/*",
)
MAX_FILE_CHARS = 60_000
DEFAULT_PRIORITY_THRESHOLD = 0.5

Ranker = Callable[[Path, Sequence[Finding]], list[RankedFinding]]
ExtraFindings = Callable[[str], Sequence[Finding]]


@dataclass(frozen=True)
class RepairOptions:
    """Switches for the tool and for each ablation of RQ3."""

    use_retrieval: bool = True
    use_router: bool = True
    use_verification: bool = True
    priority_threshold: float = DEFAULT_PRIORITY_THRESHOLD
    max_attempts: int = MAX_ATTEMPTS
    max_files: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def iter_source_files(
    project_dir: Path, excludes: Iterable[str] = DEFAULT_EXCLUDES
) -> Iterator[Path]:
    """Yield Python and JavaScript files in a stable order, skipping vendored paths."""
    patterns = tuple(excludes)
    for path in sorted(project_dir.rglob("*")):
        if not path.is_file() or detect_language(path) is None:
            continue
        relative = path.relative_to(project_dir).as_posix()
        if not any(fnmatch.fnmatch(relative, pattern) for pattern in patterns):
            yield path


def rank_without_model(_path: Path, findings: Sequence[Finding]) -> list[RankedFinding]:
    """Keep the analyser's own order, as the unrouted configurations do."""
    return [RankedFinding(item, 1.0) for item in findings]


@dataclass
class ProjectRepairRun:
    project_dir: Path
    model: BaseLlm
    ranker: Ranker = rank_without_model
    options: RepairOptions = field(default_factory=RepairOptions)
    workspace: GitWorkspace | None = None
    test_runner: PytestRunner | None = None
    retriever: GuidelineRetriever | None = None
    tracker: ModelCallTracker = field(default_factory=ModelCallTracker)
    extra_findings: ExtraFindings | None = None
    file_filter: Sequence[str] | None = None

    def __post_init__(self) -> None:
        self.retriever = self.retriever or default_retriever()
        self.outcomes: list[FileRepairOutcome] = []
        self.baseline_tests = None

    def _select_files(self) -> list[Path]:
        if self.file_filter is not None:
            return [self.project_dir / item for item in self.file_filter]
        files = list(iter_source_files(self.project_dir))
        return files[: self.options.max_files] if self.options.max_files else files

    def run(
        self, on_outcome: Callable[[FileRepairOutcome], None] | None = None
    ) -> list[FileRepairOutcome]:
        if self.test_runner is not None and self.options.use_verification:
            self.baseline_tests = self.test_runner.run()
        if self.workspace is not None:
            self.workspace.start_branch()
        for path in self._select_files():
            outcome = self.repair_file(path)
            self.outcomes.append(outcome)
            if on_outcome:
                on_outcome(outcome)
        return self.outcomes

    def repair_file(self, path: Path) -> FileRepairOutcome:
        started = time.monotonic()
        relative = path.relative_to(self.project_dir).as_posix()
        language = detect_language(path)
        assert language is not None
        source = path.read_bytes().decode("utf-8", errors="surrogateescape")
        outcome = FileRepairOutcome(relative, language.value, "clean")

        findings = analyse_file(path, relative)
        outcome.findings_before = findings
        extra = list(self.extra_findings(relative)) if self.extra_findings else []
        if not findings and not extra:
            outcome.wall_seconds = time.monotonic() - started
            return outcome

        ranked = sorted(self.ranker(path, [*findings, *extra]), key=lambda item: -item.priority)
        if self.options.use_router:
            selected = [item for item in ranked if item.priority >= self.options.priority_threshold]
        else:
            selected = ranked
        outcome.selected = selected
        if not selected:
            outcome.status = "skipped_by_router"
            outcome.wall_seconds = time.monotonic() - started
            return outcome
        if len(source) > MAX_FILE_CHARS:
            outcome.status = "skipped_too_large"
            outcome.wall_seconds = time.monotonic() - started
            return outcome

        targeted = tuple(item.finding for item in selected)
        guideline_text = (
            format_guidelines(self.retriever.for_findings(targeted))
            if self.options.use_retrieval
            else ""
        )
        request = RepairRequest(
            path,
            relative,
            language,
            source,
            tuple(findings),
            targeted,
            guideline_text,
        )
        verifier = PatchVerifier(
            test_runner=self.test_runner if self.options.use_verification else None,
            baseline_tests=self.baseline_tests,
        )
        calls_before = LlmUsage(**asdict(self.tracker.usage))
        loop = run_repair_loop(
            self.model,
            request,
            verifier,
            self.tracker,
            self.options.max_attempts,
            skip_verification=not self.options.use_verification,
        )
        outcome.usage = _usage_since(calls_before, self.tracker.usage)
        outcome.attempts = loop.attempts
        outcome.rejection_stages = [v.stage for v in loop.verdicts if not v.accepted]

        if loop.accepted_source is None:
            outcome.status = "rejected"
        else:
            self._replace(path, relative, loop.accepted_source)
            outcome.status = "repaired"
            outcome.delta = compare_findings(findings, analyse_file(path, relative))
        outcome.wall_seconds = time.monotonic() - started
        return outcome

    def _replace(self, path: Path, relative: str, candidate: str) -> None:
        """Write only after the verifier has accepted, atomically, on the repair branch."""
        if self.workspace is not None:
            self.workspace.commit_file(
                path, candidate, f"Repair guideline violations in {relative}"
            )
        else:
            write_atomically(path, candidate)


def _usage_since(before: LlmUsage, after: LlmUsage) -> LlmUsage:
    return LlmUsage(
        after.calls - before.calls,
        after.prompt_tokens - before.prompt_tokens,
        after.completion_tokens - before.completion_tokens,
        after.seconds - before.seconds,
    )
