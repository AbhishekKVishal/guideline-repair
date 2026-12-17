"""Generate violating/compliant JavaScript pairs with an LLM, kept only if the oracle agrees."""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from guideline_repair.analysis.javascript_analyser import run_eslint
from guideline_repair.analysis.javascript_syntax import has_syntax_error
from guideline_repair.knowledge.rule_retriever import GuidelineRetriever

BATCH_SIZE = 10
_PAIR_BLOCK = re.compile(
    r"```(?:js|javascript)?\s*//\s*VIOLATING\s*\n(.*?)```\s*```(?:js|javascript)?\s*//\s*COMPLIANT\s*\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)

SYSTEM_INSTRUCTION = """\
You write realistic JavaScript functions for a code-quality dataset. Each function must
look like production code from a real library: a plausible purpose, meaningful names, and
no comment or name mentioning the rule. Vary the domain, style and length across examples."""


@dataclass(frozen=True)
class CodePair:
    rule_id: str
    violating: str
    compliant: str

    def to_dict(self) -> dict:
        return asdict(self)


def build_generation_prompt(
    rule_id: str, focus: str, guideline_text: str, count: int, batch: int
) -> str:
    return (
        f"Rule: {rule_id}\nWhat it catches: {focus}\nSpecification:\n{guideline_text}\n\n"
        f"Write {count} different pairs. Batch {batch}: choose domains you have not used yet.\n"
        "Each pair has a function that violates exactly this rule, and the same function "
        "corrected so it complies. Use exactly this format for every pair:\n\n"
        "```javascript\n// VIOLATING\nfunction ...\n```\n"
        "```javascript\n// COMPLIANT\nfunction ...\n```"
    )


def parse_pairs(response: str, rule_id: str) -> list[CodePair]:
    return [
        CodePair(rule_id, violating.strip(), compliant.strip())
        for violating, compliant in _PAIR_BLOCK.findall(response)
    ]


def generate_pairs_for_rule(
    rule_id: str,
    focus: str,
    retriever: GuidelineRetriever,
    complete: Callable[[str, str], str],
    target_pairs: int,
) -> list[CodePair]:
    """Ask for pairs in batches until the target number of raw candidates is reached."""
    entry = retriever.lookup(rule_id)
    guideline = entry.text if entry else focus
    pairs: list[CodePair] = []
    batch = 0
    # Twice the expected number of calls, so one bad response cannot stall a rule.
    maximum_batches = (2 * target_pairs) // BATCH_SIZE + 1
    while len(pairs) < target_pairs and batch < maximum_batches:
        batch += 1
        prompt = build_generation_prompt(rule_id, focus, guideline, BATCH_SIZE, batch)
        pairs.extend(parse_pairs(complete(prompt, SYSTEM_INSTRUCTION), rule_id))
    return pairs


def oracle_verdict(pair: CodePair) -> str:
    """Classify a pair with the analyser. Only ``confirmed`` pairs may be used."""
    if has_syntax_error(pair.violating) or has_syntax_error(pair.compliant):
        return "syntax_error"
    if pair.violating.strip() == pair.compliant.strip():
        return "identical"
    with tempfile.TemporaryDirectory() as directory:
        violating_path = Path(directory) / "violating.js"
        compliant_path = Path(directory) / "compliant.js"
        violating_path.write_text(pair.violating, encoding="utf-8")
        compliant_path.write_text(pair.compliant, encoding="utf-8")
        violating_rules = {item.rule_id for item in run_eslint(violating_path)}
        compliant_rules = {item.rule_id for item in run_eslint(compliant_path)}
    if pair.rule_id not in violating_rules:
        return "not_violating"
    if pair.rule_id in compliant_rules:
        return "not_compliant"
    return "confirmed"


def validate_with_oracle(pairs: Sequence[CodePair]) -> tuple[list[CodePair], dict[str, int]]:
    confirmed: list[CodePair] = []
    verdicts: dict[str, int] = {}
    for pair in pairs:
        verdict = oracle_verdict(pair)
        verdicts[verdict] = verdicts.get(verdict, 0) + 1
        if verdict == "confirmed":
            confirmed.append(pair)
    return confirmed, verdicts


def load_rules(config: dict) -> list[dict]:
    return list(config["rules"])


def write_pairs(path: Path, pairs: Sequence[CodePair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for pair in pairs:
            handle.write(json.dumps(pair.to_dict(), ensure_ascii=False) + "\n")


def read_pairs(path: Path) -> list[CodePair]:
    with path.open(encoding="utf-8") as handle:
        return [CodePair(**json.loads(line)) for line in handle if line.strip()]
