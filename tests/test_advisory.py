from google.genai import types

from guideline_repair.agents.advisory_agent import (
    answer_question,
    build_read_only_tools,
    extract_citations,
)
from guideline_repair.knowledge.rule_retriever import GuidelineEntry, GuidelineRetriever
from guideline_repair.llm.usage_tracking import ModelCallTracker


def test_citations_are_extracted_exactly():
    assert extract_citations("See [rule:F401] and [rule: E501 ]; not [F841].") == {"F401", "E501"}


def test_tool_set_has_no_writing_capability(tmp_path):
    path = tmp_path / "a.py"
    path.write_text("x = 1\n", encoding="utf-8")
    names = {tool.__name__ for tool in build_read_only_tools(path, [], GuidelineRetriever([]))}
    assert names == {"get_findings", "read_file", "lookup_guideline"}


def test_answer_is_grounded_only_when_citations_match_exactly(tmp_path, scripted_llm):
    path = tmp_path / "a.py"
    path.write_text("import os\n", encoding="utf-8")
    retriever = GuidelineRetriever([GuidelineEntry("F401", "ruff", "unused-import", "Remove it.")])
    model = scripted_llm(
        "Line 1 imports os without using it [rule:F401].",
        tool_calls=[types.FunctionCall(name="get_findings", args={})],
    )
    original = path.read_text(encoding="utf-8")
    answer = answer_question(
        path, "Where did I go wrong?", model, ModelCallTracker(cache_dir=None), retriever
    )
    assert answer.cited_rules == {"F401"}
    assert answer.is_grounded
    assert path.read_text(encoding="utf-8") == original

    hallucinated = scripted_llm("Also see [rule:F401] and [rule:E999].")
    answer = answer_question(
        path, "Why?", hallucinated, ModelCallTracker(cache_dir=None), retriever
    )
    assert not answer.is_grounded
