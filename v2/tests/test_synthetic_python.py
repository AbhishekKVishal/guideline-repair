import json

from hybrid_repair.data.synthetic_python import (
    PythonPair,
    build_synthetic_python_rows,
    generate_rule_pairs,
    pair_verdict,
    parse_pairs,
    read_pairs,
    structure_key,
    write_pairs,
)
from hybrid_repair.domain import TokenUsage
from hybrid_repair.llm.gemini_file_client import LlmReply

VIOLATING = (
    "def total(prices):\n    runningSum = 0\n    for price in prices:\n"
    "        runningSum += price\n    return runningSum\n"
)
COMPLIANT = VIOLATING.replace("runningSum", "running_sum")
RENAMED = VIOLATING.replace("runningSum", "accTotal").replace("prices", "costs")
BROKEN = "def total(prices:\n    return 0\n"


class FakeLlm:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def generate(self, prompt, system, attachment=None, json_output=False):
        self.prompts.append(prompt)
        return LlmReply(self.replies.pop(0), TokenUsage(1, 10, 20, 0.0, 0))


def reply(*pairs):
    return json.dumps(
        {"examples": [{"domain": "shop", "violating": v, "compliant": c} for v, c in pairs]}
    )


def test_parse_accepts_fenced_json_and_skips_malformed_items():
    text = (
        "```json\n"
        + json.dumps({"examples": [{"violating": "a", "compliant": "b"}, {"violating": 3}, "junk"]})
        + "\n```"
    )
    assert parse_pairs(text, "python:S117") == [PythonPair("python:S117", "", "a", "b")]
    assert parse_pairs("not json", "python:S117") == []


def test_verdict_uses_the_checker_not_the_llm():
    assert pair_verdict(PythonPair("python:S117", "", VIOLATING, COMPLIANT), 3, 80) == "confirmed"
    assert pair_verdict(PythonPair("python:S117", "", COMPLIANT, COMPLIANT), 3, 80) == "identical"
    assert pair_verdict(PythonPair("python:S117", "", BROKEN, COMPLIANT), 3, 80) == "syntax_error"
    assert pair_verdict(PythonPair("python:S117", "", COMPLIANT, VIOLATING), 3, 80) == (
        "not_violating"
    )
    assert pair_verdict(PythonPair("python:S1481", "", VIOLATING, COMPLIANT), 3, 80) == (
        "not_violating"
    )


def test_renamed_copies_count_as_duplicates():
    assert structure_key(VIOLATING) == structure_key(RENAMED)
    assert structure_key(VIOLATING) != structure_key(COMPLIANT + "\nX = 1\n")


def test_generation_stops_once_enough_pairs_are_confirmed():
    llm = FakeLlm(
        [
            reply((VIOLATING, COMPLIANT), (RENAMED, COMPLIANT), (BROKEN, COMPLIANT)),
            reply((COMPLIANT, VIOLATING)),
        ]
    )
    kept, funnel = generate_rule_pairs(llm, "python:S117", 1, 3, 5, 3, 80, set())
    assert [pair.violating for pair in kept] == [VIOLATING.strip()]
    assert funnel["batches"] == 1
    assert funnel["verdicts"] == {"confirmed": 1, "duplicate": 1, "syntax_error": 1}
    assert "python:S117" in llm.prompts[0]


def test_rows_are_labelled_by_the_checker_for_trusted_rules_only(tmp_path):
    path = tmp_path / "pairs.jsonl"
    write_pairs(path, [PythonPair("python:S117", "shop", VIOLATING, COMPLIANT)])
    pairs = read_pairs(path)
    rows = build_synthetic_python_rows(pairs, ["python:S117"], set(), 3, 80)
    assert sorted(map(tuple, rows["rules"])) == [(), ("python:S117",)]
    assert set(rows["split"]) == {"train"}
    assert build_synthetic_python_rows(pairs, ["python:S1481"], set(), 3, 80).empty
