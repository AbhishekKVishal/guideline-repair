"""The prompted LLM rung of the RQ1 ladder: no training, one prompt per finding."""

from __future__ import annotations

import json
import re
from collections.abc import Callable

import numpy as np
import pandas as pd

MAX_FUNCTION_CHARS = 6000
_JSON_OBJECT = re.compile(r"\{.*?\}", re.DOTALL)

SYSTEM_INSTRUCTION = """\
You are an experienced open-source maintainer judging static-analysis findings. Predict
whether the project's developers will make this finding disappear within their next three
releases. Many findings are never acted on: developers tend to fix what matters to them
and ignore the rest. Answer only with JSON: {"probability": <number between 0 and 1>}"""


def build_prompt(record: dict) -> str:
    source = record["function_source"][:MAX_FUNCTION_CHARS]
    return (
        f"Rule: {record['rule']}\n"
        f"Severity: {record['severity']}\n"
        f"Finding: {record['message']}\n"
        f"File: {record['file_path']}\n"
        f"Function:\n```python\n{source}\n```"
    )


def parse_probability(response: str) -> float | None:
    """Read the probability from a response; None means an unparsable answer."""
    match = _JSON_OBJECT.search(response)
    if not match:
        return None
    try:
        value = float(json.loads(match.group())["probability"])
    except (ValueError, KeyError, TypeError):
        return None
    return value if 0.0 <= value <= 1.0 else None


def predict_with_llm(
    records: pd.DataFrame, complete: Callable[[str, str], str]
) -> tuple[np.ndarray, int]:
    """Return positive-class probabilities and the count of unusable answers.

    Unusable answers are scored as 0.5, which is a wrong-or-chance prediction rather than a
    dropped record, so a model cannot look better by refusing the hard cases.
    """
    probabilities = []
    unusable = 0
    for record in records.to_dict("records"):
        value = parse_probability(complete(build_prompt(record), SYSTEM_INSTRUCTION))
        if value is None:
            unusable += 1
            value = 0.5
        probabilities.append(value)
    return np.asarray(probabilities), unusable
