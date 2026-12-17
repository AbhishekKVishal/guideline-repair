"""LLM-written Python examples of each guideline rule, kept only when the rule checker agrees.

Gemini writes pairs of small modules: one that breaks a rule, and the same module minimally
fixed. A pair is kept only if it parses, the violation lies inside a function, the rule
checker finds the rule in the violating version and not in the fixed one, and it is not a
near-copy of a pair already kept. So the labels come from the checker, never from the LLM's
say-so: the LLM supplies variety, the checker supplies the truth.

Both versions become training functions, labelled with everything the checker finds in them
(not only the rule they were written for). Synthetic functions are only ever trained on;
validation and test stay real projects.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from hybrid_repair.analysis.code_units import PYTHON
from hybrid_repair.analysis.python_rule_checks import CHECK_DESCRIPTIONS, parse_quietly
from hybrid_repair.data.python_guideline_corpus import (
    checker_lines,
    label_file_functions,
    source_hash,
)
from hybrid_repair.llm.gemini_file_client import LlmClient
from hybrid_repair.repair.guidelines import rule_guidance, rule_title

SYSTEM_INSTRUCTION = """\
You write realistic Python code for a code-quality dataset. Every example must look like
production code from a real project: a plausible purpose, meaningful names, and docstrings or
comments only where a real developer would write them. Never mention the rule, the dataset,
or the words "violating" and "compliant" in the code. Vary the domain, structure and length
from one example to the next."""

DOMAINS = (
    "payments",
    "inventory",
    "HTTP clients",
    "command-line tools",
    "data cleaning",
    "scientific computing",
    "text parsing",
    "file synchronisation",
    "scheduling",
    "authentication",
    "caching",
    "logging",
    "image metadata",
    "configuration loading",
    "geospatial data",
    "e-commerce carts",
    "game state",
    "email delivery",
    "unit conversion",
    "report generation",
    "queue workers",
    "database migrations",
    "sensor readings",
    "template rendering",
)
DOMAINS_PER_BATCH = 4
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


@dataclass(frozen=True)
class PythonPair:
    rule_id: str
    domain: str
    violating: str
    compliant: str


def batch_domains(batch: int) -> list[str]:
    start = ((batch - 1) * DOMAINS_PER_BATCH) % len(DOMAINS)
    return [DOMAINS[(start + offset) % len(DOMAINS)] for offset in range(DOMAINS_PER_BATCH)]


def generation_prompt(rule_id: str, count: int, batch: int) -> str:
    guidance = rule_guidance(rule_id)
    return (
        f"Rule {rule_id}: {rule_title(rule_id)}\n"
        f"What counts as a violation: {CHECK_DESCRIPTIONS[rule_id]}.\n"
        + (f"Guideline: {guidance}\n" if guidance else "")
        + f"\nWrite {count} different examples (batch {batch}). Use these domains: "
        f"{', '.join(batch_domains(batch))}.\n\n"
        "Each example is a small self-contained Python 3 module of 5 to 60 lines: imports if "
        "needed, then one or a few functions, or a class with methods when the rule is about "
        "methods or attributes. The violation must be inside a function or method.\n"
        f'- "violating": breaks rule {rule_id} at least once, and otherwise follows common '
        "Python guidelines.\n"
        '- "compliant": the same module with the smallest change that fixes the violation, '
        "keeping its behaviour.\n\n"
        'Answer with JSON only: {"examples": [{"domain": "...", "violating": "<module source>", '
        '"compliant": "<module source>"}]}'
    )


def parse_pairs(text: str, rule_id: str) -> list[PythonPair]:
    try:
        payload = json.loads(_FENCE.sub("", text.strip()))
    except json.JSONDecodeError:
        return []
    items = payload.get("examples", []) if isinstance(payload, dict) else payload
    pairs = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        violating, compliant = item.get("violating"), item.get("compliant")
        if isinstance(violating, str) and isinstance(compliant, str):
            pairs.append(
                PythonPair(rule_id, str(item.get("domain", "")), violating.strip(), compliant.strip())
            )
    return pairs


def _function_rules(source: str, min_lines: int, max_lines: int) -> set[str]:
    rows = label_file_functions(source, [], min_lines, max_lines, checker_lines(source))
    return {rule for row in rows for rule in row["checked_rules"]}


def pair_verdict(pair: PythonPair, min_lines: int, max_lines: int) -> str:
    """Why a pair is rejected, or ``confirmed``. Only confirmed pairs are kept."""
    if parse_quietly(pair.violating) is None or parse_quietly(pair.compliant) is None:
        return "syntax_error"
    if source_hash(pair.violating) == source_hash(pair.compliant):
        return "identical"
    if max(len(pair.violating.splitlines()), len(pair.compliant.splitlines())) > max_lines:
        return "too_long"
    if pair.rule_id not in _function_rules(pair.violating, min_lines, max_lines):
        return "not_violating"
    if pair.rule_id in _function_rules(pair.compliant, min_lines, max_lines):
        return "not_compliant"
    return "confirmed"


class _Anonymise(ast.NodeTransformer):
    """Erase names and literal values, so a renamed copy of a kept pair is caught."""

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.Name(id="_", ctx=node.ctx)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.arg(arg="_")

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        node.attr = "_"
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        return ast.Constant(value=type(node.value).__name__)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        self.generic_visit(node)
        node.name = "_"
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        self.generic_visit(node)
        node.name = "_"
        return node


def structure_key(source: str) -> str:
    tree = parse_quietly(source)
    text = ast.dump(_Anonymise().visit(tree)) if tree is not None else source
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def generate_rule_pairs(
    llm: LlmClient,
    rule_id: str,
    target: int,
    batch_size: int,
    max_batches: int,
    min_lines: int,
    max_lines: int,
    seen: set[str],
) -> tuple[list[PythonPair], dict]:
    """Ask for batches until ``target`` pairs are confirmed or ``max_batches`` are spent."""
    kept: list[PythonPair] = []
    verdicts: Counter[str] = Counter()
    generated = batches = prompt_tokens = output_tokens = 0
    while len(kept) < target and batches < max_batches:
        batches += 1
        reply = llm.generate(
            generation_prompt(rule_id, batch_size, batches), SYSTEM_INSTRUCTION, json_output=True
        )
        prompt_tokens += reply.usage.prompt_tokens
        output_tokens += reply.usage.output_tokens
        pairs = parse_pairs(reply.text, rule_id)
        generated += len(pairs)
        for pair in pairs:
            verdict = pair_verdict(pair, min_lines, max_lines)
            if verdict == "confirmed":
                key = structure_key(pair.violating)
                if key in seen:
                    verdict = "duplicate"
                else:
                    seen.add(key)
                    kept.append(pair)
            verdicts[verdict] += 1
    funnel = {
        "rule": rule_id,
        "batches": batches,
        "generated": generated,
        "kept": len(kept),
        "verdicts": dict(verdicts),
        "prompt_tokens": prompt_tokens,
        "output_tokens": output_tokens,
    }
    return kept, funnel


def write_pairs(path: Path, pairs: Iterable[PythonPair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for pair in pairs:
            handle.write(json.dumps(asdict(pair), ensure_ascii=False) + "\n")
    temporary.replace(path)


def read_pairs(path: Path) -> list[PythonPair]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [PythonPair(**json.loads(line)) for line in handle if line.strip()]


def build_synthetic_python_rows(
    pairs: Sequence[PythonPair],
    trusted: Iterable[str],
    blocked_hashes: set[str],
    min_lines: int,
    max_lines: int,
) -> pd.DataFrame:
    """Training rows from the kept pairs, labelled by the checker.

    Only rules whose check is trusted on the real data are labelled: for any other rule the
    checker's verdict is not known to match SonarQube's. A function identical to one in the
    real corpus is dropped, so synthetic data cannot leak into validation or test.
    """
    trusted_set = set(trusted)
    rows: list[dict] = []
    seen: set[str] = set()
    for index, pair in enumerate(pairs):
        if pair.rule_id not in trusted_set:
            continue
        for variant, module in (("violating", pair.violating), ("compliant", pair.compliant)):
            for row in label_file_functions(
                module, [], min_lines, max_lines, checker_lines(module)
            ):
                key = source_hash(row["source"])
                if key in blocked_hashes or key in seen:
                    continue
                seen.add(key)
                rules = [rule for rule in row["checked_rules"] if rule in trusted_set]
                rows.append(
                    {
                        "language": PYTHON,
                        "origin": "synthetic",
                        "project": "synthetic",
                        "release": "",
                        "file_path": f"synthetic/{pair.rule_id.split(':')[1]}/{index}_{variant}.py",
                        "function": row["function"],
                        "start_line": row["start_line"],
                        "source": row["source"],
                        "rules": rules,
                        "dataset_rules": rules,
                        "split": "train",
                    }
                )
    return pd.DataFrame(rows)
