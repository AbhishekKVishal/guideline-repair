"""Records shared by the detector, the fixer and the reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

MODEL_SOURCE = "model"
LLM_SOURCE = "llm"
LINTER_SOURCE = "linter"


@dataclass(frozen=True)
class Issue:
    """One guideline violation in a file, found by the trained model, the LLM or the linter."""

    rule_id: str
    message: str
    source: str
    line: int | None = None
    end_line: int | None = None
    symbol: str = ""
    confidence: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TokenUsage:
    calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    cached_calls: int = 0

    def add(self, other: TokenUsage) -> None:
        self.calls += other.calls
        self.prompt_tokens += other.prompt_tokens
        self.output_tokens += other.output_tokens
        self.seconds += other.seconds
        self.cached_calls += other.cached_calls

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FileFixResult:
    """What happened to one file. ``status`` is one of the values in ``FIX_STATUSES``."""

    path: str
    language: str
    status: str
    model_issues: list[Issue] = field(default_factory=list)
    llm_issues: list[Issue] = field(default_factory=list)
    linter_issues: list[Issue] = field(default_factory=list)
    # What the linter still reports on the accepted rewrite.
    remaining_issues: list[Issue] = field(default_factory=list)
    attempts: int = 0
    # Linter findings left after each accepted rewrite, one entry per rewrite round.
    rounds: list[int] = field(default_factory=list)
    rejections: list[str] = field(default_factory=list)
    # Functions whose parameters the fix changed, and the other files updated to match.
    signature_changes: list[str] = field(default_factory=list)
    caller_updates: list[str] = field(default_factory=list)
    usage: TokenUsage = field(default_factory=TokenUsage)
    note: str = ""

    def to_dict(self) -> dict:
        payload = asdict(self)
        for name in ("model_issues", "llm_issues", "linter_issues", "remaining_issues"):
            payload[name] = [item.to_dict() for item in getattr(self, name)]
        return payload


FIX_STATUSES = (
    "fixed",  # rewritten file passed validation and replaced the original
    "no_issues",  # neither the model nor the LLM found anything
    "unchanged",  # the LLM returned the file as it was, judging the issues false positives
    "advisory",  # issues reported only, because the run was told not to change files
    "rejected",  # every attempt failed validation; the original is kept
    "reverted",  # replaced, then restored because the project's tests started failing
    "skipped",  # not sent to the LLM (too large or unparsable)
    "error",  # the LLM call failed
)
