"""Score advisory mode by grounding rate, and prove it leaves files untouched."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Sequence
from pathlib import Path

from google.adk.models import BaseLlm

from guideline_repair.agents.advisory_agent import answer_question
from guideline_repair.llm.usage_tracking import ModelCallTracker, RequestPacer
from guideline_repair.paths import RESULTS_DIR

OUTPUT_PATH = RESULTS_DIR / "rq3" / "advisory_grounding.json"
QUESTION = "Where did I go wrong in this file, and why?"


def select_files(files: Sequence[Path], count: int, seed: int) -> list[Path]:
    generator = random.Random(seed)
    return sorted(generator.sample(list(files), min(count, len(files))))


def measure_grounding(files: Sequence[Path], model: BaseLlm, question: str = QUESTION) -> dict:
    """Grounding rate: the share of answers whose citations match the verdict exactly."""
    tracker = ModelCallTracker(namespace="advisory", pacer=RequestPacer(10))
    rows = []
    for path in files:
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        answer = answer_question(path, question, model, tracker)
        rows.append(
            {
                "file": path.as_posix(),
                "grounded": answer.is_grounded,
                "cited": sorted(answer.cited_rules),
                "verdict": sorted(answer.pipeline_rules),
                "hallucinated": sorted(answer.cited_rules - answer.pipeline_rules),
                "omitted": sorted(answer.pipeline_rules - answer.cited_rules),
                "file_unchanged": hashlib.sha256(path.read_bytes()).hexdigest() == before,
            }
        )
    result = {
        "answers": len(rows),
        "grounding_rate": sum(row["grounded"] for row in rows) / max(len(rows), 1),
        "answers_with_hallucinated_rule": sum(bool(row["hallucinated"]) for row in rows),
        "all_files_unchanged": all(row["file_unchanged"] for row in rows),
        "llm_calls": tracker.usage.calls,
        "total_tokens": tracker.usage.total_tokens,
        "details": rows,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
